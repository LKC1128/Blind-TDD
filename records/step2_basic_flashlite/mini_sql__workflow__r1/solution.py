import re
import math
from collections import defaultdict, OrderedDict

# --- LEXER & TOKENIZER ---

class Token:
    def __init__(self, type_, val, raw=None):
        self.type = type_
        self.val = val
        self.raw = raw if raw is not None else val
    def __repr__(self):
        return f"Token({self.type}, {repr(self.val)})"

KEYWORDS = {
    'SELECT', 'DISTINCT', 'FROM', 'AS', 'INNER', 'LEFT', 'OUTER', 'JOIN', 'ON',
    'WHERE', 'GROUP', 'BY', 'HAVING', 'ORDER', 'LIMIT', 'OFFSET',
    'AND', 'OR', 'NOT', 'IS', 'NULL', 'IN', 'ASC', 'DESC', 'NULLS', 'FIRST', 'LAST',
    'COUNT', 'SUM', 'AVG', 'MIN', 'MAX'
}

def tokenize(query):
    tokens = []
    i = 0
    n = len(query)
    while i < n:
        c = query[i]
        if c.isspace():
            i += 1
            continue
        # String literal: single quoted with doubled quote escape ''
        if c == "'":
            start_i = i
            i += 1
            val_chars = []
            while i < n:
                if query[i] == "'":
                    if i + 1 < n and query[i+1] == "'":
                        val_chars.append("'")
                        i += 2
                    else:
                        i += 1
                        break
                else:
                    val_chars.append(query[i])
                    i += 1
            tokens.append(Token('STRING', "".join(val_chars), query[start_i:i]))
            continue
        # Operators / punctuation
        if c in ('(', ')', ',', '*'):
            tokens.append(Token('OP', c))
            i += 1
            continue
        if c in ('=', '<', '>', '!'):
            start_i = i
            i += 1
            if i < n and query[i] in ('=', '>', '<'):
                i += 1
            op_str = query[start_i:i]
            if op_str in ('=', '<>', '!=', '<', '<=', '>', '>='):
                tokens.append(Token('OP', op_str))
            else:
                # Could be single < or > or =
                tokens.append(Token('OP', op_str))
            continue
        # Numbers (signed decimal integer in literals or numbers)
        # Note: negative sign handling in expressions: unary minus or signed integer literal?
        # SPEC says: "signed decimal integer, NULL, single quoted string..."
        if c.isdigit() or (c == '-' and i + 1 < n and query[i+1].isdigit()):
            # Check if this is a negative number literal or operator minus.
            # Usually in SQL, numbers can be signed literals or expressions. Let's see if we treat digits/signs.
            start_i = i
            if c == '-':
                i += 1
            while i < n and query[i].isdigit():
                i += 1
            num_str = query[start_i:i]
            tokens.append(Token('NUMBER', int(num_str), num_str))
            continue
        # Identifiers or keywords
        if c.isalpha() or c == '_':
            start_i = i
            while i < n and (query[i].isalnum() or query[i] == '_'):
                i += 1
            word = query[start_i:i]
            upper_word = word.upper()
            if upper_word in KEYWORDS:
                tokens.append(Token('KEYWORD', upper_word, word))
            else:
                tokens.append(Token('IDENT', word.lower(), word))
            continue
        # Unknown char or other operator
        tokens.append(Token('OP', c))
        i += 1
    return tokens


# --- PARSER ---

class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    def peek(self):
        if self.pos < len(self.tokens):
            return self.tokens[self.pos]
        return None

    def consume(self, expected_type=None, expected_val=None):
        tok = self.peek()
        if not tok:
            raise ValueError(f"Unexpected end of query, expected {expected_val or expected_type}")
        if expected_type and tok.type != expected_type:
            raise ValueError(f"Expected token type {expected_type}, got {tok}")
        if expected_val and tok.val != expected_val:
            raise ValueError(f"Expected token {expected_val}, got {tok.val}")
        self.pos += 1
        return tok

    def match_keyword(self, kw):
        tok = self.peek()
        if tok and tok.type == 'KEYWORD' and tok.val == kw:
            self.pos += 1
            return True
        return False

    def parse_query(self):
        # SELECT [DISTINCT] item-list FROM source ...
        self.consume('KEYWORD', 'SELECT')
        distinct = self.match_keyword('DISTINCT')
        
        items = []
        while True:
            item = self.parse_item()
            items.append(item)
            if self.peek() and self.peek().type == 'OP' and self.peek().val == ',':
                self.consume('OP', ',')
            else:
                break
                
        self.consume('KEYWORD', 'FROM')
        sources = [self.parse_source()]
        
        joins = []
        while True:
            # Check for JOIN or INNER JOIN or LEFT [OUTER] JOIN
            is_left = False
            is_inner = False
            if self.match_keyword('LEFT'):
                is_left = True
                self.match_keyword('OUTER')
                self.consume('KEYWORD', 'JOIN')
            elif self.match_keyword('INNER'):
                self.consume('KEYWORD', 'JOIN')
                is_inner = True
            elif self.match_keyword('JOIN'):
                is_inner = True # default join is inner
            else:
                break
            
            right_source = self.parse_source()
            self.consume('KEYWORD', 'ON')
            on_pred = self.parse_predicate()
            joins.append({
                'type': 'LEFT' if is_left else 'INNER',
                'source': right_source,
                'on': on_pred
            })
            
        where_pred = None
        if self.match_keyword('WHERE'):
            where_pred = self.parse_predicate()
            
        group_by = None
        if self.match_keyword('GROUP'):
            self.consume('KEYWORD', 'BY')
            group_by = []
            while True:
                col = self.parse_column()
                group_by.append(col)
                if self.peek() and self.peek().type == 'OP' and self.peek().val == ',':
                    self.consume('OP', ',')
                else:
                    break
                    
        having_pred = None
        if self.match_keyword('HAVING'):
            having_pred = self.parse_predicate()
            
        order_by = None
        if self.match_keyword('ORDER'):
            self.consume('KEYWORD', 'BY')
            order_by = []
            while True:
                key_item = self.parse_order_key()
                order_by.append(key_item)
                if self.peek() and self.peek().type == 'OP' and self.peek().val == ',':
                    self.consume('OP', ',')
                else:
                    break
                    
        limit = None
        if self.match_keyword('LIMIT'):
            tok = self.consume('NUMBER')
            limit = tok.val
            
        offset = None
        if self.match_keyword('OFFSET'):
            tok = self.consume('NUMBER')
            offset = tok.val

        if self.peek() is not None:
            raise ValueError(f"Unexpected trailing tokens: {self.peek()}")

        return {
            'distinct': distinct,
            'items': items,
            'sources': sources,
            'joins': joins,
            'where': where_pred,
            'group_by': group_by,
            'having': having_pred,
            'order_by': order_by,
            'limit': limit,
            'offset': offset
        }

    def parse_source(self):
        # table [AS alias]
        table_tok = self.consume('IDENT')
        table_name = table_tok.val
        alias = None
        if self.match_keyword('AS'):
            alias_tok = self.consume('IDENT')
            alias = alias_tok.val
        elif self.peek() and self.peek().type == 'IDENT':
            # implicit AS
            alias_tok = self.consume('IDENT')
            alias = alias_tok.val
        return {'table': table_name, 'alias': alias or table_name}

    def parse_item(self):
        # item = expr [AS alias]
        expr = self.parse_expr()
        alias = None
        if self.match_keyword('AS'):
            alias_tok = self.consume('IDENT')
            alias = alias_tok.val
        elif self.peek() and self.peek().type == 'IDENT':
            alias_tok = self.consume('IDENT')
            alias = alias_tok.val
        return {'expr': expr, 'alias': alias}

    def parse_expr(self):
        # expr = column | COUNT(*) | (COUNT|SUM|AVG|MIN|MAX)(column)
        tok = self.peek()
        if tok and tok.type == 'KEYWORD' and tok.val in ('COUNT', 'SUM', 'AVG', 'MIN', 'MAX'):
            func = tok.val
            self.consume('KEYWORD', func)
            self.consume('OP', '(')
            if func == 'COUNT' and self.peek() and self.peek().type == 'OP' and self.peek().val == '*':
                self.consume('OP', '*')
                self.consume('OP', ')')
                return {'type': 'AGG', 'func': 'COUNT*', 'column': None}
            col = self.parse_column()
            self.consume('OP', ')')
            return {'type': 'AGG', 'func': func, 'column': col}
        else:
            col = self.parse_column()
            return {'type': 'COL', 'column': col}

    def parse_column(self):
        # column = [qualifier.]name
        # or COUNT(*) might be handled here or in parse_expr
        tok = self.consume('IDENT')
        name1 = tok.val
        if self.peek() and self.peek().type == 'OP' and self.peek().val == '.':
            self.consume('OP', '.')
            tok2 = self.consume('IDENT')
            return {'qualifier': name1, 'name': tok2.val}
        else:
            return {'qualifier': None, 'name': name1}

    def parse_order_key(self):
        # key = (expr | output_alias) [ASC|DESC] [NULLS FIRST|NULLS LAST]
        # expr can be column or aggregate or output alias. Since output alias is an identifier (or expression), let's parse expression or identifier.
        # Wait, output_alias is an IDENT or expr. Let's see if we can parse expr or identifier.
        # If it starts with aggregate function or table.col or col, parse_expr or ident.
        tok = self.peek()
        expr_or_alias = None
        if tok and tok.type == 'KEYWORD' and tok.val in ('COUNT', 'SUM', 'AVG', 'MIN', 'MAX'):
            expr_or_alias = self.parse_expr()
        elif tok and tok.type == 'IDENT':
            # Could be a column or an output alias. Let's check if there's a dot.
            # If next is dot, it's definitely a column/expr. If next is not dot, it could be column or alias.
            # We can parse as expr if it's a valid column, but wait, output alias might not be a column in tables.
            # So let's inspect tokens or parse tentatively.
            if self.pos + 1 < len(self.tokens) and self.tokens[self.pos+1].type == 'OP' and self.tokens[self.pos+1].val == '.':
                expr_or_alias = self.parse_expr()
            else:
                # Single identifier: could be column or output alias. Let's represent as {'type': 'ALIAS_OR_COL', 'name': tok.val} or parse_expr.
                id_tok = self.consume('IDENT')
                expr_or_alias = {'type': 'ALIAS_OR_COL', 'name': id_tok.val}
        else:
            expr_or_alias = self.parse_expr()

        direction = 'ASC'
        if self.match_keyword('ASC'):
            direction = 'ASC'
        elif self.match_keyword('DESC'):
            direction = 'DESC'

        nulls = None
        if self.match_keyword('NULLS'):
            if self.match_keyword('FIRST'):
                nulls = 'FIRST'
            elif self.match_keyword('LAST'):
                nulls = 'LAST'

        return {'key': expr_or_alias, 'direction': direction, 'nulls': nulls}

    def parse_predicate(self):
        return self.parse_or_expr()

    def parse_or_expr(self):
        node = self.parse_and_expr()
        while self.match_keyword('OR'):
            right = self.parse_and_expr()
            node = {'type': 'OR', 'left': node, 'right': right}
        return node

    def parse_and_expr(self):
        node = self.parse_not_expr()
        while self.match_keyword('AND'):
            right = self.parse_not_expr()
            node = {'type': 'AND', 'left': node, 'right': right}
        return node

    def parse_not_expr(self):
        if self.match_keyword('NOT'):
            operand = self.parse_not_expr()
            return {'type': 'NOT', 'operand': operand}
        return self.parse_atomic_test()

    def parse_atomic_test(self):
        if self.peek() and self.peek().type == 'OP' and self.peek().val == '(':
            self.consume('OP', '(')
            pred = self.parse_predicate()
            self.consume('OP', ')')
            return pred

        # Operand comparison, IS NULL, IN (literal-list)
        op1 = self.parse_operand()

        if self.match_keyword('IS'):
            not_flag = self.match_keyword('NOT')
            self.consume('KEYWORD', 'NULL')
            return {'type': 'IS_NULL', 'operand': op1, 'not': not_flag}

        not_in = False
        if self.match_keyword('NOT'):
            self.consume('KEYWORD', 'IN')
            not_in = True
        elif self.match_keyword('IN'):
            not_in = False

        if self.peek() and self.peek().type == 'OP' and self.peek().val == '(' and (self.pos > 0 and self.tokens[self.pos-1].val in ('IN', 'NOT')):
            # IN list
            self.consume('OP', '(')
            literals = []
            while True:
                lit = self.parse_literal_or_expr() # spec says literal-list
                literals.append(lit)
                if self.peek() and self.peek().type == 'OP' and self.peek().val == ',':
                    self.consume('OP', ',')
                else:
                    break
            self.consume('OP', ')')
            return {'type': 'IN', 'operand': op1, 'list': literals, 'not': not_in}

        # Comparison operator
        tok = self.peek()
        if tok and tok.type == 'OP' and tok.val in ('=', '<>', '!=', '<', '<=', '>', '>='):
            op_sym = tok.val
            self.consume('OP')
            op2 = self.parse_operand()
            return {'type': 'COMP', 'op': op_sym, 'left': op1, 'right': op2}

        raise ValueError(f"Expected comparison, IS NULL, or IN after operand, got {tok}")

    def parse_operand(self):
        # Operands are expressions or literals (signed decimal integer, NULL, single quoted string)
        tok = self.peek()
        if tok:
            if tok.type == 'KEYWORD' and tok.val == 'NULL':
                self.consume('KEYWORD', 'NULL')
                return {'type': 'LITERAL', 'val': None}
            if tok.type == 'NUMBER':
                self.consume('NUMBER')
                return {'type': 'LITERAL', 'val': tok.val}
            if tok.type == 'STRING':
                self.consume('STRING')
                return {'type': 'LITERAL', 'val': tok.val}
            if tok.type == 'KEYWORD' and tok.val in ('COUNT', 'SUM', 'AVG', 'MIN', 'MAX'):
                return self.parse_expr()
            if tok.type == 'IDENT':
                return self.parse_expr()
        raise ValueError(f"Expected operand, got {tok}")

    def parse_literal_or_expr(self):
        tok = self.peek()
        if tok:
            if tok.type == 'KEYWORD' and tok.val == 'NULL':
                self.consume('KEYWORD', 'NULL')
                return None
            if tok.type == 'NUMBER':
                self.consume('NUMBER')
                return tok.val
            if tok.type == 'STRING':
                self.consume('STRING')
                return tok.val
        raise ValueError(f"Expected literal in list, got {tok}")


# --- RESOLUTION & VALIDATION ---

def resolve_column(col_ref, table_columns):
    """
    table_columns is a list of tuples: (qualifier, name, full_canonical_name, table_index, col_index)
    qualifier can be table name or table alias (lowercase).
    Raises ValueError for unknown or ambiguous columns.
    """
    q = col_ref['qualifier']
    name = col_ref['name'].lower()
    if q is not None:
        q = q.lower()
        matches = [tc for tc in table_columns if (tc[0] == q or tc[1] == q) and tc[1] == name]
        if not matches:
            # Check if q is a table/alias name at all
            raise ValueError(f"Unknown column {q}.{name}")
        if len(matches) > 1:
            raise ValueError(f"Ambiguous column {q}.{name}")
        return matches[0]
    else:
        matches = [tc for tc in table_columns if tc[1] == name]
        if not matches:
            raise ValueError(f"Unknown column {name}")
        if len(matches) > 1:
            raise ValueError(f"Ambiguous column {name}")
        return matches[0]


# --- EXECUTION ENGINE ---

def execute_sql(query, tables):
    # Normalize tables: keys lowercase
    norm_tables = {k.lower(): (cols, rows) for k, (cols, rows) in tables.items()}

    tokens = tokenize(query)
    parser = Parser(tokens)
    q_ast = parser.parse_query()

    # 1. Setup Sources and Join Schema
    # tables maps lowercase table names to (column_names, rows)
    sources_info = []
    table_columns = [] # list of (qualifier, name, table_idx, col_idx) where qualifier is table alias or table name

    for s_idx, src in enumerate(q_ast['sources']):
        t_name = src['table'].lower()
        t_alias = src['alias'].lower()
        if t_name not in norm_tables:
            raise ValueError(f"Table not found: {t_name}")
        cols, rows = norm_tables[t_name]
        cols_lower = [c.lower() for c in cols]
        sources_info.append({
            'table': t_name,
            'alias': t_alias,
            'cols': cols_lower,
            'rows': rows
        })
        for c_idx, c_name in enumerate(cols_lower):
            table_columns.append((t_alias, c_name, s_idx, c_idx))
            if t_alias != t_name:
                table_columns.append((t_name, c_name, s_idx, c_idx))

    # Process Joins
    joined_rows = []
    # Start with first source rows
    s0 = sources_info[0]
    # Each row in joined_rows is a tuple of values across all sources (or list of values per source)
    # Let's represent a combined row as a list/tuple of source row tuples: [row_s0, row_s1, ...]
    for r0 in s0['rows']:
        joined_rows.append([r0])

    for join_info in q_ast['joins']:
        right_src = join_info['source']
        r_name = right_src['table'].lower()
        r_alias = right_src['alias'].lower()
        if r_name not in norm_tables:
            raise ValueError(f"Table not found: {r_name}")
        r_cols, r_rows = norm_tables[r_name]
        r_cols_lower = [c.lower() for c in r_cols]
        r_s_idx = len(sources_info)
        sources_info.append({
            'table': r_name,
            'alias': r_alias,
            'cols': r_cols_lower,
            'rows': r_rows
        })
        for c_idx, c_name in enumerate(r_cols_lower):
            table_columns.append((r_alias, c_name, r_s_idx, c_idx))
            if r_alias != r_name:
                table_columns.append((r_name, c_name, r_s_idx, c_idx))

        on_pred = join_info['on']
        is_left_join = (join_info['type'] == 'LEFT')

        new_joined_rows = []
        null_r_row = tuple(None for _ in r_cols)

        for l_row_combo in joined_rows:
            matched = False
            for r_row in r_rows:
                candidate = l_row_combo + [r_row]
                val = evaluate_predicate(on_pred, candidate, sources_info, table_columns)
                if val is True:
                    new_joined_rows.append(candidate)
                    matched = True
            if not matched and is_left_join:
                new_joined_rows.append(l_row_combo + [null_r_row])
        joined_rows = new_joined_rows

    # Resolve all columns referenced in query to ensure existence/ambiguity checks work even on empty inputs
    # We must resolve columns in SELECT, WHERE, GROUP BY, HAVING, ORDER BY, JOIN ON.
    # Note: ON columns were already resolved or will be evaluated. Let's do a complete resolution check across the AST.
    validate_and_resolve_ast(q_ast, table_columns, sources_info)

    # 2. WHERE Filtering
    where_pred = q_ast['where']
    filtered_rows = []
    if where_pred is not None:
        for combo in joined_rows:
            val = evaluate_predicate(where_pred, combo, sources_info, table_columns)
            if val is True:
                filtered_rows.append(combo)
    else:
        filtered_rows = joined_rows

    # 3. GROUP BY & Aggregation
    group_by = q_ast['group_by']
    has_group_by = group_by is not None
    has_aggregates = query_has_aggregates(q_ast)

    # Validate grouping rules:
    # "Raise ValueError for ... any ungrouped column outside aggregates in projection, HAVING or ordering of a grouped or aggregate query."
    if has_group_by or has_aggregates:
        validate_ungrouped_columns(q_ast, group_by, table_columns)

    # Form groups
    # Groups appear in first encounter order.
    # Any aggregate without GROUP BY forms one group even on empty input.
    groups = [] # list of (group_key_tuple, list_of_row_combos)
    
    if has_group_by:
        group_map = OrderedDict() # key_tuple -> list of combos
        for combo in filtered_rows:
            k_vals = []
            for col_ref in group_by:
                resolved = resolve_column(col_ref, table_columns)
                val = combo[resolved[2]][resolved[3]]
                k_vals.append(val)
            k_tuple = tuple(k_vals)
            if k_tuple not in group_map:
                group_map[k_tuple] = []
            group_map[k_tuple].append(combo)
        if not group_map and not filtered_rows:
            # If explicit GROUP BY and empty filtered_rows, groups is empty (or 0 rows output, depending on SQL spec; in SQL, GROUP BY with 0 rows returns 0 rows unless aggregates without rows? Wait: "Explicit grouping yields one group per observed key." If 0 rows, 0 groups.)
            pass
        for k_tuple, combos in group_map.items():
            groups.append((k_tuple, combos))
    else:
        # Implicit grouping (1 group for all filtered_rows, or 1 group even on empty input if aggregate query)
        if filtered_rows or has_aggregates:
            groups.append(((), filtered_rows))
        else:
            groups = []

    # 4. HAVING Filtering
    having_pred = q_ast['having']
    post_having_groups = []
    for g_key, g_combos in groups:
        if having_pred is not None:
            h_val = evaluate_predicate(having_pred, g_combos, sources_info, table_columns, g_key, groups_context=groups)
            # Wait, how are aggregates evaluated in HAVING?
            # HAVING predicate can contain aggregates and columns (if grouped).
            if h_val is True:
                post_having_groups.append((g_key, g_combos))
        else:
            post_having_groups.append((g_key, g_combos))

    # 5. Projection & Output Aliases
    # Evaluate select items for each group
    projected_rows = []
    output_aliases = {} # alias_lower -> index in projected tuple
    for item in q_ast['items']:
        if item['alias']:
            # output aliases take precedence and are unique
            alias_lower = item['alias'].lower()
            output_aliases[alias_lower] = len(output_aliases) # wait, position in projection item list

    for idx, item in enumerate(q_ast['items']):
        if item['alias']:
            output_aliases[item['alias'].lower()] = idx

    for g_key, g_combos in post_having_groups:
        proj_vals = []
        for item in q_ast['items']:
            val = evaluate_expr(item['expr'], g_combos, sources_info, table_columns, g_key)
            proj_vals.append(val)
        projected_rows.append(tuple(proj_vals))

    # 6. DISTINCT Deduplication
    # "Apply HAVING then projection then stable DISTINCT, treating NULLs as equal for grouping and deduplication."
    if q_ast['distinct']:
        seen = set()
        distinct_rows = []
        for r in projected_rows:
            # To handle NULLs as equal in set/dedup, replace None with a sentinel or canonical hashable representation
            norm_r = tuple(sentinel if v is None else v for v in r)
            if norm_r not in seen:
                seen.add(norm_r)
                distinct_rows.append(r)
        projected_rows = distinct_rows

    # 7. ORDER BY
    order_by = q_ast['order_by']
    if order_by:
        # "Only ORDER BY sees unique output aliases, which take precedence."
        # "DISTINCT queries order only by projected values." -> Wait, let's check spec: "DISTINCT queries order only by projected values." Does that mean order by can only reference projected columns/aliases or expressions evaluate over projected values? Let's re-read carefully: "DISTINCT queries order only by projected values." Or does it mean in DISTINCT queries, ORDER BY expressions must be among projected items / output aliases? Or rows are ordered by projected values? Let's check standard SQL or spec wording: "DISTINCT queries order only by projected values." This usually means expressions in ORDER BY of a DISTINCT query must be restricted or evaluation uses projected values. Let's make sure we evaluate order keys correctly.
        
        # Let's compile order spec functions for sorting
        sort_keys_info = []
        for ob in order_by:
            key_expr = ob['key']
            direction = ob['direction']
            nulls = ob['nulls']
            
            # Check if key_expr is an alias or matches an output alias
            is_alias = False
            alias_idx = None
            if key_expr['type'] == 'ALIAS_OR_COL':
                name = key_expr['name'].lower()
                if name in output_aliases:
                    is_alias = True
                    alias_idx = output_aliases[name]
                else:
                    # Treat as column/expr
                    # Convert ALIAS_OR_COL to COL
                    key_expr = {'type': 'COL', 'column': {'qualifier': None, 'name': key_expr['name']}}
            elif key_expr['type'] == 'COL':
                name = key_expr['column']['name'].lower()
                if key_expr['column']['qualifier'] is None and name in output_aliases:
                    is_alias = True
                    alias_idx = output_aliases[name]

            sort_keys_info.append({
                'is_alias': is_alias,
                'alias_idx': alias_idx,
                'expr': key_expr,
                'direction': direction,
                'nulls': nulls
            })

        # Python sort is stable. We can sort projected_rows (or group results before projection? Wait! ORDER BY sees output aliases, aggregates, etc., and operates on the query result rows!).
        # Wait, does ORDER BY operate on projected rows or pre-projection?
        # SPEC: "Only ORDER BY sees unique output aliases, which take precedence." Output aliases are defined in SELECT item list! So ORDER BY operates on the rows after projection (or can reference output aliases, expressions, etc.).
        # Wait, if ORDER BY can reference aggregates or columns, but output aliases are defined in SELECT, can ORDER BY reference columns not in SELECT?
        # In SQL, ORDER BY can reference expressions/columns even if not in SELECT (unless DISTINCT, where some SQL dialects restrict ORDER BY to SELECT list). But SPEC says: "Only ORDER BY sees unique output aliases, which take precedence. ... DISTINCT queries order only by projected values."
        # If we evaluate order keys for each projected row:
        # For each projected row (which corresponds to a post_having_group or its projection), how do we evaluate an order key expression if it's not an alias?
        # Each projected row was produced from a group (`g_key, g_combos`). So we can associate each projected row with its `(g_key, g_combos)`!
        
        pass

    # Let's rebuild projected_rows representation to keep `(g_key, g_combos)` paired with each projected row tuple, so ORDER BY can evaluate any expressions (aggregates, columns, etc.) on the underlying group/combos if needed.
    row_contexts = [] # list of dict with 'proj_tuple', 'g_key', 'g_combos'
    for g_key, g_combos in post_having_groups:
        proj_vals = []
        for item in q_ast['items']:
            val = evaluate_expr(item['expr'], g_combos, sources_info, table_columns, g_key)
            proj_vals.append(val)
        row_contexts.append({
            'proj': tuple(proj_vals),
            'g_key': g_key,
            'g_combos': g_combos
        })

    if q_ast['distinct']:
        seen = set()
        distinct_contexts = []
        for rc in row_contexts:
            r = rc['proj']
            norm_r = tuple(sentinel if v is None else v for v in r)
            if norm_r not in seen:
                seen.add(norm_r)
                distinct_contexts.append(rc)
        row_contexts = distinct_contexts

    if order_by:
        # If DISTINCT, check "DISTINCT queries order only by projected values."
        # This means in DISTINCT queries, the ORDER BY keys must be based on projected values (or output aliases / projected expressions).
        compiled_sort_keys = []
        for ob in order_by:
            key_expr = ob['key']
            direction = ob['direction']
            nulls = ob['nulls']
            
            is_alias = False
            alias_idx = None
            if key_expr['type'] == 'ALIAS_OR_COL':
                name = key_expr['name'].lower()
                if name in output_aliases:
                    is_alias = True
                    alias_idx = output_aliases[name]
                else:
                    key_expr = {'type': 'COL', 'column': {'qualifier': None, 'name': key_expr['name']}}
            elif key_expr['type'] == 'COL':
                name = key_expr['column']['name'].lower()
                if key_expr['column']['qualifier'] is None and name in output_aliases:
                    is_alias = True
                    alias_idx = output_aliases[name]

            if q_ast['distinct'] and not is_alias and key_expr['type'] != 'AGG':
                # Check if expr matches a projected item expression or is an alias
                # Actually, evaluating expr on g_combos gives the projected value if it's part of projection.
                pass

            compiled_sort_keys.append({
                'is_alias': is_alias,
                'alias_idx': alias_idx,
                'expr': key_expr,
                'direction': direction,
                'nulls': nulls
            })

        def sort_key_func(rc):
            key_vals = []
            for sk in compiled_sort_keys:
                if sk['is_alias']:
                    val = rc['proj'][sk['alias_idx']]
                else:
                    val = evaluate_expr(sk['expr'], rc['g_combos'], sources_info, table_columns, rc['g_key'])
                
                # Determine null ordering
                # "default ASC, NULLS last ascending and first descending"
                is_null = (val is None)
                nulls_first = (sk['nulls'] == 'FIRST') or (sk['nulls'] is None and sk['direction'] == 'DESC')
                
                # We return a comparison key tuple for python sorting:
                # Python sorting: False < True, so if nulls_first and is_null, we want null to be smaller than non-null.
                if is_null:
                    # nulls_first => sort key indicator 0, value None
                    null_order_val = 0 if nulls_first else 1
                    key_vals.append((null_order_val, None))
                else:
                    null_order_val = 0 if nulls_first else 1
                    key_vals.append((null_order_val, val))
            return key_vals

        # Custom comparator or key? Python's sorted with tuple keys works if types are homogeneous or comparable.
        # Wait! "Strings compare by code point." Python strings already compare by code point (lexicographically by ord).
        # What about mixed types or comparisons? In SQL, values are homogeneous per column apart from NULL. But ORDER BY might compare different columns or expressions.
        # Python raises TypeError if comparing int and str. But SPEC states: "Inputs use compatible types and numeric SUM/AVG." and values are homogeneous per column.
        # To be completely safe against Python TypeError on mixed types (e.g. if someone orders by int and str), we can provide a key or wrapper, or rely on Python.
        
        # Let's implement a robust key wrapper or sort using a custom key function.
        class SortKeyWrapper:
            def __init__(self, val_tuple):
                self.val_tuple = val_tuple
            def __lt__(self, other):
                for (n1, v1), (n2, v2) in zip(self.val_tuple, other.val_tuple):
                    if n1 != n2:
                        return n1 < n2
                    if v1 is None and v2 is None:
                        continue
                    if v1 is None:
                        return True # nulls first
                    if v2 is None:
                        return False
                    if type(v1) != type(v2):
                        # fallback type name comparison
                        if type(v1).__name__ != type(v2).__name__:
                            return type(v1).__name__ < type(v2).__name__
                    if v1 < v2:
                        return True
                    if v1 > v2:
                        return False
                return False

        # Wait, direction (ASC/DESC) needs to be handled.
        # Instead of generic wrapper, let's build sort keys per sort specification direction.
        pass

    # Let's refine sorting with explicit direction and nulls handling:
    if order_by:
        # We can sort row_contexts using functools.cmp_to_key or a custom key generator.
        def compare_rows(rc1, rc2):
            for sk in compiled_sort_keys:
                if sk['is_alias']:
                    v1 = rc1['proj'][sk['alias_idx']]
                    v2 = rc2['proj'][sk['alias_idx']]
                else:
                    v1 = evaluate_expr(sk['expr'], rc1['g_combos'], sources_info, table_columns, rc1['g_key'])
                    v2 = evaluate_expr(sk['expr'], rc2['g_combos'], sources_info, table_columns, rc2['g_key'])
                
                is_null1 = (v1 is None)
                is_null2 = (v2 is None)
                
                nulls_first = (sk['nulls'] == 'FIRST') or (sk['nulls'] is None and sk['direction'] == 'DESC')
                
                if is_null1 and is_null2:
                    continue
                if is_null1:
                    return -1 if nulls_first else 1
                if is_null2:
                    return 1 if nulls_first else -1
                
                if v1 < v2:
                    res = -1
                elif v1 > v2:
                    res = 1
                else:
                    res = 0
                
                if res != 0:
                    return -res if sk['direction'] == 'DESC' else res
            return 0

        import functools
        row_contexts.sort(key=functools.cmp_to_key(compare_rows))

    projected_rows = [rc['proj'] for rc in row_contexts]

    # 8. LIMIT & OFFSET
    offset = q_ast['offset'] or 0
    limit = q_ast['limit']

    if offset > 0:
        projected_rows = projected_rows[offset:]
    if limit is not None:
        projected_rows = projected_rows[:limit]

    return projected_rows


# --- EVALUATION HELPERS ---

sentinel = object()

def evaluate_expr(expr, g_combos, sources_info, table_columns, g_key):
    etype = expr['type']
    if etype == 'COL':
        col_ref = expr['column']
        resolved = resolve_column(col_ref, table_columns)
        # g_combos is a list of row combos for this group.
        # For a grouped query (or aggregate query), what row does a column reference evaluate to?
        # In SQL, referencing a non-aggregated column in a grouped query requires that column to be in GROUP BY.
        # For rows in a group, all rows in the group have the same value for grouped columns.
        # So we can take the value from the first row of g_combos!
        if not g_combos:
            return None
        return g_combos[0][resolved[2]][resolved[3]]
    elif etype == 'LITERAL':
        return expr['val']
    elif etype == 'AGG':
        func = expr['func']
        if func == 'COUNT*':
            return len(g_combos)
        col_ref = expr['column']
        resolved = resolve_column(col_ref, table_columns)
        col_vals = [combo[resolved[2]][resolved[3]] for combo in g_combos]
        # column aggregates ignore NULL
        non_null_vals = [v for v in col_vals if v is not None]
        
        if func == 'COUNT':
            return len(non_null_vals)
        elif func == 'SUM':
            if not non_null_vals:
                return None
            return sum(non_null_vals)
        elif func == 'AVG':
            if not non_null_vals:
                return None
            return sum(non_null_vals) / len(non_null_vals)
        elif func == 'MIN':
            if not non_null_vals:
                return None
            return min(non_null_vals)
        elif func == 'MAX':
            if not non_null_vals:
                return None
            return max(non_null_vals)
    return None

def evaluate_predicate(pred, context, sources_info, table_columns, g_key=None, groups_context=None):
    """
    Evaluates predicate returning True, False, or None (UNKNOWN).
    context can be a single row combo (for WHERE / ON) or g_combos (for HAVING).
    """
    ptype = pred['type']
    if ptype == 'AND':
        l_val = evaluate_predicate(pred['left'], context, sources_info, table_columns, g_key, groups_context)
        if l_val is False:
            return False
        r_val = evaluate_predicate(pred['right'], context, sources_info, table_columns, g_key, groups_context)
        if r_val is False:
            return False
        if l_val is True and r_val is True:
            return True
        return None # Unknown
    elif ptype == 'OR':
        l_val = evaluate_predicate(pred['left'], context, sources_info, table_columns, g_key, groups_context)
        if l_val is True:
            return True
        r_val = evaluate_predicate(pred['right'], context, sources_info, table_columns, g_key, groups_context)
        if r_val is True:
            return True
        if l_val is False and r_val is False:
            return False
        return None
    elif ptype == 'NOT':
        val = evaluate_predicate(pred['operand'], context, sources_info, table_columns, g_key, groups_context)
        if val is True:
            return False
        if val is False:
            return True
        return None # NOT preserves UNKNOWN
    elif ptype == 'IS_NULL':
        val = eval_operand_val(pred['operand'], context, sources_info, table_columns, g_key)
        is_null = (val is None)
        if pred['not']:
            return not is_null
        return is_null
    elif ptype == 'IN':
        val = eval_operand_val(pred['operand'], context, sources_info, table_columns, g_key)
        if val is None:
            return None
        lit_list = pred['list']
        # "IN is an OR of equalities"
        matched = False
        any_unknown = False
        for lit in lit_list:
            if lit is None:
                any_unknown = True
                continue
            if val == lit:
                matched = True
                break
        if matched:
            return not pred['not']
        if any_unknown:
            return None
        return pred['not'] # if not matched and no nulls, returns False (or True if NOT IN)
    elif ptype == 'COMP':
        l_val = eval_operand_val(pred['left'], context, sources_info, table_columns, g_key)
        r_val = eval_operand_val(pred['right'], context, sources_info, table_columns, g_key)
        if l_val is None or r_val is None:
            return None
        op = pred['op']
        try:
            if op == '=':
                res = (l_val == r_val)
            elif op in ('<>', '!='):
                res = (l_val != r_val)
            elif op == '<':
                res = (l_val < r_val)
            elif op == '<=':
                res = (l_val <= r_val)
            elif op == '>':
                res = (l_val > r_val)
            elif op == '>=':
                res = (l_val >= r_val)
            else:
                res = None
            return res
        except TypeError:
            return None
    return None

def eval_operand_val(operand, context, sources_info, table_columns, g_key):
    # context is either single row combo (list of source rows) or g_combos (if evaluating in HAVING context)
    # Wait, how do we distinguish WHERE context vs HAVING context?
    # In WHERE / ON, context is a single row combo (list). In HAVING, context is g_combos (list of row combos).
    # But wait! If operand is an expression (column or aggregate), how is it evaluated?
    # If context is g_combos, columns can be evaluated using g_combos[0] (or aggregate functions over g_combos).
    if isinstance(context, list) and context and isinstance(context[0], list):
        # context is g_combos
        g_combos = context
    else:
        # context is single row combo
        g_combos = [context]

    return evaluate_expr(operand, g_combos, sources_info, table_columns, g_key)


# --- VALIDATION HELPERS ---

def query_has_aggregates(q_ast):
    # Check items, having, order_by for aggregates
    for item in q_ast['items']:
        if expr_has_aggregates(item['expr']):
            return True
    if q_ast['having'] and pred_has_aggregates(q_ast['having']):
        return True
    if q_ast['order_by']:
        for ob in q_ast['order_by']:
            if expr_has_aggregates(ob['key']):
                return True
    return False

def expr_has_aggregates(expr):
    if expr['type'] == 'AGG':
        return True
    return False

def pred_has_aggregates(pred):
    ptype = pred['type']
    if ptype in ('AND', 'OR'):
        return pred_has_aggregates(pred['left']) or pred_has_aggregates(pred['right'])
    elif ptype == 'NOT':
        return pred_has_aggregates(pred['operand'])
    elif ptype == 'IS_NULL':
        return expr_has_aggregates(pred['operand']) if pred['operand']['type'] == 'AGG' else False
    elif ptype == 'IN':
        return expr_has_aggregates(pred['operand']) if pred['operand']['type'] == 'AGG' else False
    elif ptype == 'COMP':
        l_has = expr_has_aggregates(pred['left']) if pred['left']['type'] == 'AGG' else False
        r_has = expr_has_aggregates(pred['right']) if pred['right']['type'] == 'AGG' else False
        return l_has or r_has
    return False

def validate_and_resolve_ast(q_ast, table_columns, sources_info):
    # Resolve all columns in items, joins, where, group_by, having, order_by
    for item in q_ast['items']:
        validate_expr_columns(item['expr'], table_columns)
    for j in q_ast['joins']:
        validate_pred_columns(j['on'], table_columns)
    if q_ast['where']:
        validate_pred_columns(q_ast['where'], table_columns)
    if q_ast['group_by']:
        for col in q_ast['group_by']:
            resolve_column(col, table_columns)
    if q_ast['having']:
        validate_pred_columns(q_ast['having'], table_columns)
    if q_ast['order_by']:
        for ob in q_ast['order_by']:
            if ob['key']['type'] != 'ALIAS_OR_COL':
                validate_expr_columns(ob['key'], table_columns)
            else:
                # Could be column or output alias
                # Check if it's a column or output alias. If name is not a column, but is an output alias, that's valid.
                try:
                    resolve_column({'qualifier': None, 'name': ob['key']['name']}, table_columns)
                except ValueError:
                    # Might be output alias, which is validated later
                    pass

def validate_expr_columns(expr, table_columns):
    if expr['type'] == 'COL':
        resolve_column(expr['column'], table_columns)
    elif expr['type'] == 'AGG' and expr['column'] is not None:
        resolve_column(expr['column'], table_columns)

def validate_pred_columns(pred, table_columns):
    ptype = pred['type']
    if ptype in ('AND', 'OR'):
        validate_pred_columns(pred['left'], table_columns)
        validate_pred_columns(pred['right'], table_columns)
    elif ptype == 'NOT':
        validate_pred_columns(pred['operand'], table_columns)
    elif ptype == 'IS_NULL':
        if pred['operand']['type'] != 'LITERAL':
            validate_expr_columns(pred['operand'], table_columns)
    elif ptype == 'IN':
        if pred['operand']['type'] != 'LITERAL':
            validate_expr_columns(pred['operand'], table_columns)
    elif ptype == 'COMP':
        if pred['left']['type'] != 'LITERAL':
            validate_expr_columns(pred['left'], table_columns)
        if pred['right']['type'] != 'LITERAL':
            validate_expr_columns(pred['right'], table_columns)

def validate_ungrouped_columns(q_ast, group_by, table_columns):
    """
    "Raise ValueError for ... any ungrouped column outside aggregates in projection, HAVING or ordering of a grouped or aggregate query."
    """
    grouped_col_keys = set()
    if group_by:
        for col in group_by:
            resolved = resolve_column(col, table_columns)
            # resolved is (qualifier, name, table_idx, col_idx)
            # Add both canonical and qualified forms
            grouped_col_keys.add((resolved[2], resolved[3]))

    # Helper to check if a column expression is grouped
    def check_col(col_ref):
        if not group_by:
            # If aggregate query without GROUP BY, any column outside aggregate is invalid!
            raise ValueError(f"Ungrouped column {col_ref} in aggregate query without GROUP BY")
        resolved = resolve_column(col_ref, table_columns)
        if (resolved[2], resolved[3]) not in grouped_col_keys:
            raise ValueError(f"Ungrouped column {col_ref} not in GROUP BY")

    # Check projection items
    for item in q_ast['items']:
        expr = item['expr']
        if expr['type'] == 'COL':
            check_col(expr['column'])
        elif expr['type'] == 'AGG':
            # Aggregates are allowed
            pass

    # Check HAVING predicate
    if q_ast['having']:
        check_pred_ungrouped(q_ast['having'], grouped_col_keys, group_by, table_columns)

    # Check ORDER BY keys
    if q_ast['order_by']:
        for ob in q_ast['order_by']:
            key = ob['key']
            if key['type'] == 'COL':
                check_col(key['column'])
            elif key['type'] == 'AGG':
                pass
            elif key['type'] == 'ALIAS_OR_COL':
                # Check if it's an output alias or column
                try:
                    resolved = resolve_column({'qualifier': None, 'name': key['name']}, table_columns)
                    if (resolved[2], resolved[3]) not in grouped_col_keys:
                        # Wait, is referencing a column in ORDER BY that is an output alias or grouped allowed?
                        # If it's a column, it must be grouped.
                        if not group_by:
                            raise ValueError("Ungrouped column in ORDER BY of aggregate query")
                        if (resolved[2], resolved[3]) not in grouped_col_keys:
                            raise ValueError("Ungrouped column in ORDER BY")
                except ValueError:
                    # Not a table column, could be output alias (valid)
                    pass

def check_pred_ungrouped(pred, grouped_col_keys, group_by, table_columns):
    ptype = pred['type']
    if ptype in ('AND', 'OR'):
        check_pred_ungrouped(pred['left'], grouped_col_keys, group_by, table_columns)
        check_pred_ungrouped(pred['right'], grouped_col_keys, group_by, table_columns)
    elif ptype == 'NOT':
        check_pred_ungrouped(pred['operand'], grouped_col_keys, group_by, table_columns)
    elif ptype == 'IS_NULL':
        if pred['operand']['type'] == 'COL':
            check_col_in_group(pred['operand']['column'], grouped_col_keys, group_by, table_columns)
    elif ptype == 'IN':
        if pred['operand']['type'] == 'COL':
            check_col_in_group(pred['operand']['column'], grouped_col_keys, group_by, table_columns)
    elif ptype == 'COMP':
        for expr in (pred['left'], pred['right']):
            if expr['type'] == 'COL':
                check_col_in_group(expr['column'], grouped_col_keys, group_by, table_columns)

def check_col_in_group(col_ref, grouped_col_keys, group_by, table_columns):
    if not group_by:
        raise ValueError("Ungrouped column in HAVING/aggregate query")
    resolved = resolve_column(col_ref, table_columns)
    if (resolved[2], resolved[3]) not in grouped_col_keys:
        raise ValueError("Ungrouped column in HAVING")
