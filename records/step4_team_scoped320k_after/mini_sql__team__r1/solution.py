import re

def execute_sql(query, tables):
    # Tokenizer
    def tokenize(sql):
        token_spec = [
            ('STRING', r"'(''|[^'])*'"),
            ('OP', r'<>|!=|<=|>=|=|<|>'),
            ('NUMBER', r'-?\d+'),
            ('ID', r'[A-Za-z_][A-Za-z0-9_]*'),
            ('COMMA', r','),
            ('DOT', r'\.'),
            ('LPAREN', r'\('),
            ('RPAREN', r'\)'),
            ('STAR', r'\*'),
            ('WHITESPACE', r'\s+'),
            ('MISMATCH', r'.'),
        ]
        tok_regex = '|'.join(f'(?P<{name}>{pattern})' for name, pattern in token_spec)
        tokens = []
        for mo in re.finditer(tok_regex, sql):
            kind = mo.lastgroup
            value = mo.group(kind)
            if kind == 'WHITESPACE':
                continue
            elif kind == 'MISMATCH':
                raise ValueError(f'Unexpected token {value!r}')
            elif kind == 'STRING':
                inner = value[1:-1].replace("''", "'")
                tokens.append(('STRING', inner))
            elif kind == 'ID':
                tokens.append(('ID', value))
            elif kind == 'NUMBER':
                tokens.append(('NUMBER', int(value)))
            elif kind == 'OP':
                tokens.append(('OP', value))
            else:
                tokens.append((kind, value))
        return tokens

    tokens = tokenize(query)
    
    class Parser:
        def __init__(self, toks):
            self.toks = toks
            self.pos = 0

        def peek(self):
            if self.pos < len(self.toks):
                return self.toks[self.pos]
            return (None, None)

        def consume(self, expected_kind=None, expected_val=None):
            kind, val = self.peek()
            if kind is None:
                raise ValueError("Unexpected end of query")
            if expected_kind and kind != expected_kind:
                raise ValueError(f"Expected token kind {expected_kind}, got {kind} ({val})")
            if expected_val and str(val).upper() != str(expected_val).upper():
                raise ValueError(f"Expected token {expected_val}, got {val}")
            self.pos += 1
            return val

        def match(self, kind, val=None):
            k, v = self.peek()
            if k == kind and (val is None or str(v).upper() == str(val).upper()):
                self.pos += 1
                return v
            return None

    parser = Parser(tokens)

    # Parse SELECT [DISTINCT] item-list FROM source ...
    parser.consume('ID', 'SELECT')
    distinct = bool(parser.match('ID', 'DISTINCT'))

    items = []
    while True:
        expr = parser_parse_expr(parser)
        alias = None
        if parser.match('ID', 'AS'):
            alias = parser.consume('ID')
        elif parser.peek()[0] == 'ID' and parser.peek()[1].upper() not in ('FROM', 'WHERE', 'GROUP', 'HAVING', 'ORDER', 'LIMIT', 'OFFSET', 'INNER', 'LEFT', 'JOIN', 'ON', 'DISTINCT'):
            alias = parser.consume('ID')
        items.append((expr, alias))
        if parser.match('COMMA'):
            continue
        break

    parser.consume('ID', 'FROM')
    sources = []
    while True:
        tbl_name = parser.consume('ID').lower()
        if tbl_name not in tables:
            raise ValueError(f"Unknown table {tbl_name}")
        tbl_alias = tbl_name
        if parser.match('ID', 'AS'):
            tbl_alias = parser.consume('ID').lower()
        elif parser.peek()[0] == 'ID' and parser.peek()[1].upper() not in ('INNER', 'LEFT', 'JOIN', 'WHERE', 'GROUP', 'HAVING', 'ORDER', 'LIMIT', 'OFFSET'):
            tbl_alias = parser.consume('ID').lower()
        sources.append((tbl_name, tbl_alias))
        
        while True:
            join_type = None
            if parser.match('ID', 'INNER'):
                parser.consume('ID', 'JOIN')
                join_type = 'INNER'
            elif parser.match('ID', 'LEFT'):
                parser.match('ID', 'OUTER')
                parser.consume('ID', 'JOIN')
                join_type = 'LEFT'
            elif parser.match('ID', 'JOIN'):
                join_type = 'INNER'
            else:
                break
            
            right_tbl = parser.consume('ID').lower()
            if right_tbl not in tables:
                raise ValueError(f"Unknown table {right_tbl}")
            right_alias = right_tbl
            if parser.match('ID', 'AS'):
                right_alias = parser.consume('ID').lower()
            elif parser.peek()[0] == 'ID' and parser.peek()[1].upper() not in ('ON', 'WHERE', 'GROUP', 'HAVING', 'ORDER', 'LIMIT', 'OFFSET', 'INNER', 'LEFT', 'JOIN'):
                right_alias = parser.consume('ID').lower()
            
            parser.consume('ID', 'ON')
            on_pred = parser_parse_predicate(parser)
            sources.append((right_tbl, right_alias, join_type, on_pred))

        if parser.peek()[0] == 'ID' and parser.peek()[1].upper() in ('INNER', 'LEFT', 'JOIN'):
            continue
        break

    where_pred = None
    if parser.match('ID', 'WHERE'):
        where_pred = parser_parse_predicate(parser)

    group_by = None
    if parser.match('ID', 'GROUP'):
        parser.consume('ID', 'BY')
        group_by = []
        while True:
            col = parser_parse_column(parser)
            group_by.append({'type': 'column', 'val': col})
            if parser.match('COMMA'):
                continue
            break

    having_pred = None
    if parser.match('ID', 'HAVING'):
        having_pred = parser_parse_predicate(parser)

    order_by = None
    if parser.match('ID', 'ORDER'):
        parser.consume('ID', 'BY')
        order_by = []
        while True:
            key_expr = parser_parse_key_expr(parser)
            direction = 'ASC'
            if parser.match('ID', 'ASC'):
                direction = 'ASC'
            elif parser.match('ID', 'DESC'):
                direction = 'DESC'
            
            nulls = None
            if parser.match('ID', 'NULLS'):
                if parser.match('ID', 'FIRST'):
                    nulls = 'FIRST'
                elif parser.match('ID', 'LAST'):
                    nulls = 'LAST'
            
            order_by.append((key_expr, direction, nulls))
            if parser.match('COMMA'):
                continue
            break

    limit = None
    if parser.match('ID', 'LIMIT'):
        limit = parser.consume('NUMBER')

    offset = 0
    if parser.match('ID', 'OFFSET'):
        offset = parser.consume('NUMBER')

    if parser.peek()[0] is not None:
        raise ValueError(f"Unexpected trailing tokens: {parser.peek()}")

    # Schema resolution and validation
    table_columns = {} # alias -> list of col_names
    for s in sources:
        tname = s[0]
        alias = s[1]
        col_names = tables[tname][0]
        if alias in table_columns:
            raise ValueError(f"Ambiguous table alias {alias}")
        table_columns[alias] = list(col_names)

    def resolve_column(col):
        qual, name = col
        name_lower = name.lower()
        matches = []
        if qual:
            qual_lower = qual.lower()
            if qual_lower not in table_columns:
                raise ValueError(f"Unknown table qualifier {qual}")
            if name_lower in [c.lower() for c in table_columns[qual_lower]]:
                actual_col = [c for c in table_columns[qual_lower] if c.lower() == name_lower][0]
                matches.append((qual_lower, actual_col))
        else:
            for alias, cols in table_columns.items():
                if name_lower in [c.lower() for c in cols]:
                    actual_col = [c for c in cols if c.lower() == name_lower][0]
                    matches.append((alias, actual_col))
        
        if len(matches) == 0:
            raise ValueError(f"Unknown column {col}")
        if len(matches) > 1:
            raise ValueError(f"Ambiguous column {col}")
        return matches[0]

    def collect_columns_in_expr(expr):
        if expr['type'] == 'column':
            return [resolve_column(expr['val'])]
        elif expr['type'] in ('COUNT', 'SUM', 'AVG', 'MIN', 'MAX'):
            return [resolve_column(expr['val'])]
        elif expr['type'] in ('AND', 'OR'):
            return collect_columns_in_expr(expr['left']) + collect_columns_in_expr(expr['right'])
        elif expr['type'] == 'NOT':
            return collect_columns_in_expr(expr['expr'])
        elif expr['type'] in ('=', '<>', '!=', '<', '<=', '>', '>='):
            return collect_columns_in_expr(expr['left']) + collect_columns_in_expr(expr['right'])
        elif expr['type'] in ('IS_NULL', 'IS_NOT_NULL'):
            return collect_columns_in_expr(expr['expr'])
        elif expr['type'] in ('IN', 'NOT_IN'):
            return collect_columns_in_expr(expr['expr'])
        return []

    for expr, alias in items:
        collect_columns_in_expr(expr)
    if where_pred:
        collect_columns_in_expr(where_pred)
    if having_pred:
        collect_columns_in_expr(having_pred)
    if group_by:
        for gb in group_by:
            collect_columns_in_expr(gb)
    
    has_aggregate = any(expr['type'] in ('COUNT_STAR', 'COUNT', 'SUM', 'AVG', 'MIN', 'MAX') for expr, _ in items) or (having_pred is not None) or (group_by is not None)
    
    grouped_cols = set()
    if group_by:
        for gb in group_by:
            grouped_cols.add(resolve_column(gb['val']))

    def check_ungrouped(expr):
        if expr['type'] == 'column':
            c = resolve_column(expr['val'])
            if group_by is not None:
                if c not in grouped_cols:
                    raise ValueError(f"Ungrouped column {c} outside aggregate")
            else:
                raise ValueError(f"Column {c} outside aggregate in aggregate query")
        elif expr['type'] in ('AND', 'OR'):
            check_ungrouped(expr['left'])
            check_ungrouped(expr['right'])
        elif expr['type'] == 'NOT':
            check_ungrouped(expr['expr'])
        elif expr['type'] in ('=', '<>', '!=', '<', '<=', '>', '>='):
            check_ungrouped(expr['left'])
            check_ungrouped(expr['right'])
        elif expr['type'] in ('IS_NULL', 'IS_NOT_NULL'):
            check_ungrouped(expr['expr'])
        elif expr['type'] in ('IN', 'NOT_IN'):
            check_ungrouped(expr['expr'])

    if has_aggregate and group_by is None:
        for expr, _ in items:
            if expr['type'] == 'column':
                raise ValueError("Ungrouped column in aggregate query")
            elif expr['type'] not in ('COUNT_STAR', 'COUNT', 'SUM', 'AVG', 'MIN', 'MAX', 'literal'):
                check_ungrouped(expr)
        if having_pred:
            check_ungrouped(having_pred)
    elif group_by is not None:
        for expr, _ in items:
            if expr['type'] == 'column':
                c = resolve_column(expr['val'])
                if c not in grouped_cols:
                    raise ValueError("Ungrouped column in projection")
            elif expr['type'] not in ('COUNT_STAR', 'COUNT', 'SUM', 'AVG', 'MIN', 'MAX', 'literal'):
                check_ungrouped(expr)
        if having_pred:
            check_ungrouped(having_pred)

    # Perform Joins
    current_rows = []
    t0_name, t0_alias = sources[0]
    t0_cols = tables[t0_name][0]
    t0_data = tables[t0_name][1]
    for row in t0_data:
        current_rows.append({t0_alias: {t0_cols[i]: row[i] for i in range(len(t0_cols))}})

    for join_info in sources[1:]:
        right_name, right_alias, join_type, on_pred = join_info
        right_cols = tables[right_name][0]
        right_data = tables[right_name][1]
        
        new_rows = []
        for left_row in current_rows:
            matched = False
            for r_row in right_data:
                r_dict = {right_alias: {right_cols[i]: r_row[i] for i in range(len(right_cols))}}
                combined = {**left_row, **r_dict}
                if eval_predicate(on_pred, combined) is True:
                    matched = True
                    new_rows.append(combined)
            if not matched and join_type == 'LEFT':
                r_dict = {right_alias: {c: None for c in right_cols}}
                combined = {**left_row, **r_dict}
                new_rows.append(combined)
        current_rows = new_rows

    filtered_rows = []
    for row in current_rows:
        if where_pred is None or eval_predicate(where_pred, row) is True:
            filtered_rows.append(row)

    groups = []
    if group_by is not None:
        group_map = {}
        group_order = []
        for row in filtered_rows:
            g_key = tuple(eval_expr(e, row) for e in group_by)
            if g_key not in group_map:
                group_map[g_key] = []
                group_order.append(g_key)
            group_map[g_key].append(row)
        for g_key in group_order:
            groups.append((g_key, group_map[g_key]))
    elif has_aggregate:
        groups.append(((), filtered_rows))
    else:
        for row in filtered_rows:
            groups.append(((), [row]))

    having_passed_groups = []
    for g_key, g_rows in groups:
        if having_pred is not None:
            if eval_predicate(having_pred, g_rows, is_group=True) is True:
                having_passed_groups.append((g_key, g_rows))
        else:
            having_passed_groups.append((g_key, g_rows))

    projected_rows = []
    for g_key, g_rows in having_passed_groups:
        proj_vals = []
        for expr, alias in items:
            val = eval_project_expr(expr, g_rows)
            proj_vals.append(val)
        projected_rows.append(tuple(proj_vals))

    if distinct:
        seen = set()
        deduped = []
        for row in projected_rows:
            if row not in seen:
                seen.add(row)
                deduped.append(row)
        projected_rows = deduped

    output_aliases = {}
    for i, (expr, alias) in enumerate(items):
        if alias:
            output_aliases[alias.lower()] = i

    if order_by:
        sort_keys_info = []
        for key_expr, direction, nulls in order_by:
            if key_expr.get('type') == 'identifier':
                alias_name = key_expr['val'].lower()
                if alias_name in output_aliases:
                    col_idx = output_aliases[alias_name]
                    expr_to_eval = ('output_idx', col_idx)
                else:
                    expr_to_eval = ('expr', key_expr)
            else:
                expr_to_eval = ('expr', key_expr)
            sort_keys_info.append((expr_to_eval, direction, nulls))

        paired = list(zip(projected_rows, having_passed_groups))
        
        def sort_key_func(item):
            proj_row, (g_key, g_rows) = item
            keys = []
            for expr_info, direction, nulls in sort_keys_info:
                if expr_info[0] == 'output_idx':
                    val = proj_row[expr_info[1]]
                else:
                    val = eval_project_expr(expr_info[1], g_rows)
                
                if nulls is None:
                    is_null = 1 if val is None else 0
                    if direction == 'DESC':
                        is_null = 0 if val is None else 1
                else:
                    is_null = 0 if nulls == 'FIRST' else 1
                
                keys.append((is_null, val if direction == 'ASC' else wrap_desc_val(val)))
            return tuple(keys)

        paired.sort(key=sort_key_func)
        projected_rows = [p[0] for p in paired]

    if offset > 0:
        projected_rows = projected_rows[offset:]
    if limit is not None:
        projected_rows = projected_rows[:limit]

    return projected_rows


def wrap_desc_val(val):
    if val is None:
        return None
    return DescWrapper(val)

class DescWrapper:
    def __init__(self, val):
        self.val = val
    def __lt__(self, other):
        return self.val > other.val
    def __eq__(self, other):
        return self.val == other.val


def eval_expr(expr, row):
    if expr['type'] == 'literal':
        return expr['val']
    elif expr['type'] == 'column':
        alias, col_name = resolve_column_in_row(expr['val'], row)
        return row[alias][col_name]
    return None

def resolve_column_in_row(col, row):
    qual, name = col
    name_lower = name.lower()
    if qual:
        qual_lower = qual.lower()
        actual_col = [c for c in row[qual_lower].keys() if c.lower() == name_lower][0]
        return qual_lower, actual_col
    else:
        for alias, cols in row.items():
            for c in cols.keys():
                if c.lower() == name_lower:
                    return alias, c
    raise ValueError(f"Column {col} not found in row")

def eval_predicate(pred, context, is_group=False):
    ptype = pred['type']
    if ptype == 'AND':
        l = eval_predicate(pred['left'], context, is_group)
        r = eval_predicate(pred['right'], context, is_group)
        if l is False or r is False:
            return False
        if l is True and r is True:
            return True
        return None
    elif ptype == 'OR':
        l = eval_predicate(pred['left'], context, is_group)
        r = eval_predicate(pred['right'], context, is_group)
        if l is True or r is True:
            return True
        if l is False and r is False:
            return False
        return None
    elif ptype == 'NOT':
        val = eval_predicate(pred['expr'], context, is_group)
        if val is True:
            return False
        if val is False:
            return True
        return None
    elif ptype == 'IS_NULL':
        val = eval_expr_general(pred['expr'], context, is_group)
        return val is None
    elif ptype == 'IS_NOT_NULL':
        val = eval_expr_general(pred['expr'], context, is_group)
        return val is not None
    elif ptype in ('IN', 'NOT_IN'):
        left_val = eval_expr_general(pred['expr'], context, is_group)
        literals = pred['literals']
        if left_val is None:
            res = None
        else:
            any_true = False
            any_null = False
            for lit in literals:
                if lit is None:
                    any_null = True
                elif left_val == lit:
                    any_true = True
            if any_true:
                res = True
            elif any_null:
                res = None
            else:
                res = False
        if ptype == 'NOT_IN':
            if res is True:
                return False
            if res is False:
                return True
            return None
        return res
    elif ptype in ('=', '<>', '!=', '<', '<=', '>', '>='):
        l_val = eval_expr_general(pred['left'], context, is_group)
        r_val = eval_expr_general(pred['right'], context, is_group)
        if l_val is None or r_val is None:
            return None
        
        try:
            if ptype == '=':
                return l_val == r_val
            elif ptype in ('<>', '!='):
                return l_val != r_val
            elif ptype == '<':
                return l_val < r_val
            elif ptype == '<=':
                return l_val <= r_val
            elif ptype == '>':
                return l_val > r_val
            elif ptype == '>=':
                return l_val >= r_val
        except TypeError:
            return None
    return None

def eval_expr_general(expr, context, is_group):
    if is_group:
        return eval_project_expr(expr, context)
    else:
        return eval_expr(expr, context)

def eval_project_expr(expr, g_rows):
    etype = expr['type']
    if etype == 'literal':
        return expr['val']
    elif etype == 'column':
        if not g_rows:
            return None
        return eval_expr(expr, g_rows[0])
    elif etype == 'COUNT_STAR':
        return len(g_rows)
    elif etype in ('COUNT', 'SUM', 'AVG', 'MIN', 'MAX'):
        col = expr['val']
        values = []
        for row in g_rows:
            v = eval_expr({'type': 'column', 'val': col}, row)
            if v is not None:
                values.append(v)
        
        if etype == 'COUNT':
            return len(values)
        elif etype == 'SUM':
            if not values:
                return None
            return sum(values)
        elif etype == 'AVG':
            if not values:
                return None
            return sum(values) / len(values)
        elif etype == 'MIN':
            if not values:
                return None
            return min(values)
        elif etype == 'MAX':
            if not values:
                return None
            return max(values)
    return None


def parser_parse_expr(parser):
    kind, val = parser.peek()
    if kind == 'ID':
        upper_val = val.upper()
        if upper_val in ('COUNT', 'SUM', 'AVG', 'MIN', 'MAX'):
            parser.consume('ID')
            parser.consume('LPAREN')
            if upper_val == 'COUNT' and parser.peek()[0] == 'STAR':
                parser.consume('STAR')
                parser.consume('RPAREN')
                return {'type': 'COUNT_STAR'}
            else:
                col = parser_parse_column(parser)
                parser.consume('RPAREN')
                return {'type': upper_val, 'val': col}
        elif upper_val == 'NULL':
            parser.consume('ID')
            return {'type': 'literal', 'val': None}
        else:
            col = parser_parse_column(parser)
            return {'type': 'column', 'val': col}
    elif kind == 'NUMBER':
        return {'type': 'literal', 'val': parser.consume('NUMBER')}
    elif kind == 'STRING':
        return {'type': 'literal', 'val': parser.consume('STRING')}
    else:
        raise ValueError(f"Expected expression, got {val}")

def parser_parse_column(parser):
    first = parser.consume('ID')
    if parser.match('DOT'):
        name = parser.consume('ID')
        return (first, name)
    else:
        return (None, first)

def parser_parse_key_expr(parser):
    kind, val = parser.peek()
    if kind == 'ID' and val.upper() in ('COUNT', 'SUM', 'AVG', 'MIN', 'MAX'):
        return parser_parse_expr(parser)
    elif kind == 'ID':
        old_pos = parser.pos
        id_val = parser.consume('ID')
        if parser.match('DOT'):
            name = parser.consume('ID')
            return {'type': 'column', 'val': (id_val, name)}
        else:
            parser.pos = old_pos
            return {'type': 'identifier', 'val': parser.consume('ID')}
    elif kind in ('NUMBER', 'STRING'):
        return parser_parse_expr(parser)
    else:
        return parser_parse_expr(parser)

def parser_parse_predicate(parser):
    return parser_parse_or(parser)

def parser_parse_or(parser):
    node = parser_parse_and(parser)
    while parser.match('ID', 'OR'):
        right = parser_parse_and(parser)
        node = {'type': 'OR', 'left': node, 'right': right}
    return node

def parser_parse_and(parser):
    node = parser_parse_not(parser)
    while parser.match('ID', 'AND'):
        right = parser_parse_not(parser)
        node = {'type': 'AND', 'left': node, 'right': right}
    return node

def parser_parse_not(parser):
    if parser.match('ID', 'NOT'):
        expr = parser_parse_not(parser)
        return {'type': 'NOT', 'expr': expr}
    return parser_parse_atom_test(parser)

def parser_parse_atom_test(parser):
    if parser.match('LPAREN'):
        node = parser_parse_predicate(parser)
        parser.consume('RPAREN')
        return node
    
    left_expr = parser_parse_expr_for_pred(parser)
    
    if parser.match('ID', 'IS'):
        not_flag = bool(parser.match('ID', 'NOT'))
        parser.consume('ID', 'NULL')
        return {'type': 'IS_NOT_NULL' if not_flag else 'IS_NULL', 'expr': left_expr}
    
    not_in = False
    if parser.match('ID', 'NOT'):
        parser.consume('ID', 'IN')
        not_in = True
    elif parser.match('ID', 'IN'):
        pass
    else:
        kind, val = parser.peek()
        if kind == 'OP':
            op = parser.consume('OP')
            right_expr = parser_parse_expr_for_pred(parser)
            return {'type': op, 'left': left_expr, 'right': right_expr}
        else:
            raise ValueError(f"Expected comparison or test after expression, got {val}")

    if parser.match('LPAREN'):
        literals = []
        while True:
            lit = parser_parse_literal(parser)
            literals.append(lit)
            if parser.match('COMMA'):
                continue
            break
        parser.consume('RPAREN')
        return {'type': 'NOT_IN' if not_in else 'IN', 'expr': left_expr, 'literals': literals}
    else:
        raise ValueError("Expected '(' after IN")

def parser_parse_expr_for_pred(parser):
    return parser_parse_expr(parser)

def parser_parse_literal(parser):
    kind, val = parser.peek()
    if kind == 'NUMBER':
        return parser.consume('NUMBER')
    elif kind == 'STRING':
        return parser.consume('STRING')
    elif kind == 'ID' and val.upper() == 'NULL':
        parser.consume('ID')
        return None
    raise ValueError(f"Expected literal, got {val}")
