import re
import math
from collections import defaultdict, OrderedDict

def tokenize(query):
    pattern = r"('[^']*(?:''[^']*)*')|([A-Za-z_][A-Za-z0-9_]*)|(\d+)|(<=|>=|<>|!=|=|<|>)|([(),.*])"
    tokens = []
    pos = 0
    while pos < len(query):
        while pos < len(query) and query[pos].isspace():
            pos += 1
        if pos >= len(query):
            break
        match = re.match(pattern, query[pos:])
        if not match:
            raise ValueError(f"Unexpected character at pos {pos}: {query[pos:]}")
        token_str = match.group(0)
        tokens.append(token_str)
        pos += len(token_str)
    return tokens

class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    def peek(self):
        if self.pos < len(self.tokens):
            return self.tokens[self.pos]
        return None

    def peek_upper(self):
        t = self.peek()
        return t.upper() if t else None

    def consume(self, expected_upper=None):
        t = self.peek()
        if t is None:
            raise ValueError(f"Unexpected end of input, expected {expected_upper}")
        if expected_upper and t.upper() != expected_upper:
            raise ValueError(f"Expected '{expected_upper}', got '{t}'")
        self.pos += 1
        return t

    def try_consume(self, expected_upper):
        if self.peek_upper() == expected_upper:
            self.consume()
            return True
        return False

    def parse_query(self):
        self.consume("SELECT")
        distinct = self.try_consume("DISTINCT")
        
        items = []
        while True:
            items.append(self.parse_item())
            if self.peek_upper() == ",":
                self.consume()
            else:
                break
                
        self.consume("FROM")
        
        sources = []
        sources.append(self.parse_source())
        
        joins = []
        while True:
            join_type = "INNER"
            if self.peek_upper() == "INNER":
                self.consume()
                self.consume("JOIN")
                join_type = "INNER"
            elif self.peek_upper() == "LEFT":
                self.consume()
                self.try_consume("OUTER")
                self.consume("JOIN")
                join_type = "LEFT"
            elif self.peek_upper() == "JOIN":
                self.consume()
                join_type = "INNER"
            else:
                break
                
            right_source = self.parse_source()
            self.consume("ON")
            on_pred = self.parse_predicate()
            joins.append((join_type, right_source, on_pred))
            
        where_pred = None
        if self.try_consume("WHERE"):
            where_pred = self.parse_predicate()
            
        group_by = None
        if self.try_consume("GROUP"):
            self.consume("BY")
            group_by = []
            while True:
                group_by.append(self.parse_column())
                if self.peek_upper() == ",":
                    self.consume()
                else:
                    break
                    
        having_pred = None
        if self.try_consume("HAVING"):
            having_pred = self.parse_predicate()
            
        order_by = None
        if self.try_consume("ORDER"):
            self.consume("BY")
            order_by = []
            while True:
                order_by.append(self.parse_order_key())
                if self.peek_upper() == ",":
                    self.consume()
                else:
                    break
                    
        limit = None
        if self.try_consume("LIMIT"):
            lim_token = self.consume()
            if not lim_token.isdigit():
                raise ValueError("LIMIT requires unsigned integer")
            limit = int(lim_token)
            
        offset = None
        if self.try_consume("OFFSET"):
            off_token = self.consume()
            if not off_token.isdigit():
                raise ValueError("OFFSET requires unsigned integer")
            offset = int(off_token)
            
        if self.peek() is not None:
            raise ValueError(f"Unexpected trailing tokens: {self.peek()}")
            
        return {
            "distinct": distinct,
            "items": items,
            "sources": sources,
            "joins": joins,
            "where": where_pred,
            "group_by": group_by,
            "having": having_pred,
            "order_by": order_by,
            "limit": limit,
            "offset": offset
        }

    def parse_item(self):
        expr = self.parse_expr()
        alias = None
        if self.peek_upper() == "AS":
            self.consume()
            alias = self.consume()
        elif self.peek_upper() and self.peek_upper() not in (
            "FROM", "WHERE", "GROUP", "HAVING", "ORDER", "LIMIT", "OFFSET", ",", "INNER", "LEFT", "JOIN", ")"
        ):
            t = self.peek()
            if t and re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", t) and t.upper() not in ("FROM", "WHERE", "GROUP", "HAVING", "ORDER", "LIMIT", "OFFSET", "INNER", "LEFT", "JOIN", "AS"):
                alias = self.consume()
        return {"expr": expr, "alias": alias.lower() if alias else None}

    def parse_source(self):
        tbl = self.consume()
        alias = None
        if self.peek_upper() == "AS":
            self.consume()
            alias = self.consume()
        elif self.peek():
            t = self.peek()
            if t and re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", t) and t.upper() not in (
                "ON", "WHERE", "GROUP", "HAVING", "ORDER", "LIMIT", "OFFSET", "INNER", "LEFT", "JOIN", ","
            ):
                alias = self.consume()
        return {"table": tbl.lower(), "alias": alias.lower() if alias else None}

    def parse_column(self):
        t1 = self.consume()
        if self.peek_upper() == ".":
            self.consume()
            t2 = self.consume()
            return {"qualifier": t1.lower(), "name": t2.lower()}
        else:
            return {"qualifier": None, "name": t1.lower()}

    def parse_expr(self):
        t_up = self.peek_upper()
        if t_up in ("COUNT", "SUM", "AVG", "MIN", "MAX"):
            func = self.consume().upper()
            self.consume("(")
            if func == "COUNT" and self.peek_upper() == "*":
                self.consume("*")
                self.consume(")")
                return {"type": "aggregate", "func": "COUNT", "arg": "*"}
            else:
                col = self.parse_column()
                self.consume(")")
                return {"type": "aggregate", "func": func, "arg": col}
        else:
            col = self.parse_column()
            return {"type": "column", "arg": col}

    def parse_order_key(self):
        # Can be expr or output alias (identifier)
        # If starts with aggregate function or has dot or not a single identifier, parse expr or column.
        # Wait, output alias can be any identifier. Let's see if it's an expr (aggregate or column) or identifier.
        if self.peek_upper() in ("COUNT", "SUM", "AVG", "MIN", "MAX"):
            expr = self.parse_expr()
        else:
            # Check if there is a dot ahead, or if next is ASC/DESC/NULLS/comma/end or if it's an identifier.
            # If next is identifier and after that is ASC/DESC/NULLS/comma/end or nothing, could be identifier (alias) or column.
            # Actually, a column can be [qualifier.]name. If there's no dot, could be column or alias.
            # Let's save position to try parsing as expr/column or identifier.
            pos_backup = self.pos
            try:
                expr = self.parse_expr()
                # If parse_expr succeeded without error, check if followed by valid order modifiers or comma/end.
                # Wait, if someone orders by an output alias that matches a column name, ORDER BY sees unique output aliases which take precedence!
                # "Only ORDER BY sees unique output aliases, which take precedence."
                # So if an identifier matches an output alias, it refers to the output alias. If not, it resolves as a column.
                # During parsing, we can store it as an identifier or general expression/column, and resolve it during analysis!
            except Exception:
                self.pos = pos_backup
                expr = None

            if expr is None or self.is_just_identifier():
                # Let's check if it's a single identifier (which could be an output alias or column name)
                # Or if parse_expr successfully parsed a column without qualifier, it's also a column / identifier.
                pass

        # Let's refine ORDER BY key parsing:
        # key = (expr | output_alias) [ASC|DESC] [NULLS FIRST|NULLS LAST]
        # To handle output alias precedence over column names, we can parse the key expression as either:
        # - An aggregate expression (COUNT, SUM, etc.)
        # - A qualified column (`qualifier.name`)
        # - An identifier (which could be an output alias or an unqualified column name)
        
        t_up = self.peek_upper()
        if t_up in ("COUNT", "SUM", "AVG", "MIN", "MAX"):
            expr_node = self.parse_expr()
        else:
            t1 = self.consume()
            if self.peek_upper() == ".":
                self.consume()
                t2 = self.consume()
                expr_node = {"type": "column", "arg": {"qualifier": t1.lower(), "name": t2.lower()}}
            else:
                expr_node = {"type": "identifier", "name": t1.lower()}

        direction = "ASC"
        if self.try_consume("ASC"):
            direction = "ASC"
        elif self.try_consume("DESC"):
            direction = "DESC"
            
        nulls = None
        if self.peek_upper() == "NULLS":
            self.consume()
            if self.try_consume("FIRST"):
                nulls = "FIRST"
            elif self.try_consume("LAST"):
                nulls = "LAST"
            else:
                raise ValueError("Expected FIRST or LAST after NULLS")
                
        return {"expr": expr_node, "direction": direction, "nulls": nulls}

    def is_just_identifier(self):
        # helper
        return False

    def parse_predicate(self):
        return self.parse_or()

    def parse_or(self):
        node = self.parse_and()
        while self.peek_upper() == "OR":
            self.consume()
            right = self.parse_and()
            node = {"type": "op", "op": "OR", "left": node, "right": right}
        return node

    def parse_and(self):
        node = self.parse_not()
        while self.peek_upper() == "AND":
            self.consume()
            right = self.parse_not()
            node = {"type": "op", "op": "AND", "left": node, "right": right}
        return node

    def parse_not(self):
        if self.try_consume("NOT"):
            operand = self.parse_not()
            return {"type": "op", "op": "NOT", "operand": operand}
        return self.parse_atom_predicate()

    def parse_atom_predicate(self):
        if self.try_consume("("):
            pred = self.parse_predicate()
            self.consume(")")
            return pred
            
        op1 = self.parse_operand()
        
        t_up = self.peek_upper()
        if t_up == "IS":
            self.consume()
            is_not = self.try_consume("NOT")
            self.consume("NULL")
            return {"type": "is_null", "operand": op1, "not": is_not}
        elif t_up == "IN" or (t_up == "NOT" and self.tokens[self.pos+1].upper() == "IN"):
            is_not = self.try_consume("NOT")
            self.consume("IN")
            self.consume("(")
            literals = []
            while True:
                lit = self.parse_literal()
                literals.append(lit)
                if self.peek_upper() == ",":
                    self.consume()
                else:
                    break
            self.consume(")")
            return {"type": "in", "operand": op1, "not": is_not, "literals": literals}
        elif t_up in ("=", "<>", "!=", "<", "<=", ">", ">="):
            comp = self.consume()
            if comp == "<>":
                comp = "!="
            op2 = self.parse_operand()
            return {"type": "comparison", "op": comp, "left": op1, "right": op2}
        else:
            raise ValueError(f"Expected predicate operator after operand, got {self.peek()}")

    def parse_operand(self):
        t_up = self.peek_upper()
        if t_up in ("COUNT", "SUM", "AVG", "MIN", "MAX"):
            return {"type": "expr", "expr": self.parse_expr()}
        elif t_up == "NULL" or (t_up and (t_up.startswith("'") or t_up.isdigit() or (t_up.startswith("-") and t_up[1:].isdigit()))):
            return {"type": "literal", "value": self.parse_literal()}
        else:
            col = self.parse_column()
            return {"type": "expr", "expr": {"type": "column", "arg": col}}

    def parse_literal(self):
        t = self.consume()
        t_up = t.upper()
        if t_up == "NULL":
            return None
        elif t.isdigit() or (t.startswith("-") and t[1:].isdigit()):
            return int(t)
        elif t.startswith("'") and t.endswith("'"):
            inner = t[1:-1]
            return inner.replace("''", "'")
        else:
            raise ValueError(f"Invalid literal: {t}")


# Column Resolution & Validation Engine

def get_table_schema(table_name, tables):
    tbl_lower = table_name.lower()
    if tbl_lower not in tables:
        raise ValueError(f"Unknown table: {table_name}")
    col_names, rows = tables[tbl_lower]
    return [c.lower() for c in col_names], rows

def resolve_sources(sources_ast, joins_ast, tables):
    # Returns list of table sources with their resolved columns and alias mapping.
    # Each source resolved to: (table_name, alias, [column_full_names], rows)
    # column_full_names are e.g. "table.col" or "alias.col"
    resolved_sources = []
    
    # First source
    s0 = sources_ast[0]
    tbl_name = s0["table"]
    alias = s0["alias"] or tbl_name
    col_names, rows = get_table_schema(tbl_name, tables)
    
    # Check duplicate table aliases or names if needed, but standard SQL allows unique aliases.
    # Let's map column identifiers available for this source.
    source_info = {
        "table": tbl_name,
        "alias": alias,
        "columns": col_names, # original names
        "full_columns": [(alias, c) for c in col_names],
        "rows": rows
    }
    resolved_sources.append(source_info)
    
    # Joins
    for join_type, right_s, on_pred in joins_ast:
        r_tbl = right_s["table"]
        r_alias = right_s["alias"] or r_tbl
        r_col_names, r_rows = get_table_schema(r_tbl, tables)
        
        right_info = {
            "table": r_tbl,
            "alias": r_alias,
            "columns": r_col_names,
            "full_columns": [(r_alias, c) for c in r_col_names],
            "rows": r_rows
        }
        resolved_sources.append((join_type, right_info, on_pred))
        
    return resolved_sources

def resolve_column_reference(col_ref, available_sources):
    # col_ref = {"qualifier": qual, "name": name}
    qual = col_ref["qualifier"]
    name = col_ref["name"]
    
    matches = []
    # available_sources can be accumulated or specific join step sources
    for src in available_sources:
        alias = src["alias"]
        tbl = src["table"]
        for c in src["columns"]:
            if c == name:
                # check qualifier
                if qual is None or qual == alias or qual == tbl:
                    matches.append((alias, c, src))
                    
    if len(matches) == 0:
        raise ValueError(f"Unknown column: {f'{qual}.' if qual else ''}{name}")
    if len(matches) > 1:
        raise ValueError(f"Ambiguous column: {f'{qual}.' if qual else ''}{name}")
        
    return matches[0] # (alias, column_name, source_dict)

def collect_columns_in_expr(expr):
    if expr["type"] == "column":
        return [expr["arg"]]
    elif expr["type"] == "aggregate":
        if expr["arg"] == "*":
            return []
        return [expr["arg"]]
    elif expr["type"] == "identifier":
        return [{"qualifier": None, "name": expr["name"]}]
    return []

def collect_columns_in_predicate(pred):
    cols = []
    if pred["type"] == "op":
        if "left" in pred:
            cols.extend(collect_columns_in_predicate(pred["left"]))
        if "right" in pred:
            cols.extend(collect_columns_in_predicate(pred["right"]))
        if "operand" in pred:
            cols.extend(collect_columns_in_predicate(pred["operand"]))
    elif pred["type"] in ("comparison", "is_null", "in"):
        cols.extend(collect_columns_in_operand(pred["operand"]))
        if pred["type"] == "comparison":
            cols.extend(collect_columns_in_operand(pred["right"]))
    return cols

def collect_columns_in_operand(op):
    if op["type"] == "literal":
        return []
    elif op["type"] == "expr":
        return collect_columns_in_expr(op["expr"])
    return []


# Execution Engine

def execute_sql(query, tables):
    tokens = tokenize(query)
    parser = Parser(tokens)
    q = parser.parse_query()
    
    # 1. Resolve sources & joins
    sources_ast = q["sources"]
    joins_ast = q["joins"]
    
    # We need to build the joined rows step by step to support ON clause visibility ("ON sees sources through its join").
    # For each join, left sources are all sources joined so far, right source is the new table.
    
    current_sources = []
    # First source
    s0 = sources_ast[0]
    tbl_name0 = s0["table"]
    alias0 = s0["alias"] or tbl_name0
    col_names0, rows0 = get_table_schema(tbl_name0, tables)
    
    # Initial joined table representation:
    # Each row is a tuple of values corresponding to the columns of sources in order.
    # To keep track easily, let's represent a row as a list or dict mapping (alias, col_name) -> value.
    
    current_sources.append({
        "table": tbl_name0,
        "alias": alias0,
        "columns": col_names0
    })
    
    # Initial rows: list of dicts { (alias, col): val }
    joined_rows = []
    for r in rows0:
        row_dict = {}
        for c_idx, c_name in enumerate(col_names0):
            row_dict[(alias0, c_name)] = r[c_idx]
        joined_rows.append(row_dict)
        
    if not joined_rows and not joins_ast:
        # Empty table start, but we still need columns schema
        pass

    for join_type, right_s, on_pred in joins_ast:
        r_tbl = right_s["table"]
        r_alias = right_s["alias"] or r_tbl
        r_col_names, r_rows = get_table_schema(r_tbl, tables)
        
        right_source_info = {
            "table": r_tbl,
            "alias": r_alias,
            "columns": r_col_names
        }
        
        # All available sources so far (including right) for validating ON predicate
        avail_sources_for_on = current_sources + [right_source_info]
        
        # Validate columns in on_pred
        on_cols = collect_columns_in_predicate(on_pred)
        for col_ref in on_cols:
            resolve_column_reference(col_ref, avail_sources_for_on)
            
        new_joined_rows = []
        
        if not joined_rows:
            # If left side is empty, what happens?
            # For INNER JOIN: 0 rows.
            # For LEFT JOIN: left rows are empty (none), but wait, if left is empty, left join has 0 rows or NULL-extended?
            # Actually if left side has 0 rows, left join has 0 rows.
            joined_rows = []
        else:
            for l_row in joined_rows:
                matched = False
                for r_tuple in r_rows:
                    r_row_dict = {}
                    for c_idx, c_name in enumerate(r_col_names):
                        r_row_dict[(r_alias, c_name)] = r_tuple[c_idx]
                        
                    combined_row = {**l_row, **r_row_dict}
                    
                    # Evaluate ON predicate
                    val = evaluate_predicate(on_pred, combined_row, avail_sources_for_on)
                    if val is True:
                        new_joined_rows.append(combined_row)
                        matched = True
                        
                if join_type == "LEFT" and not matched:
                    # NULL-extend unmatched left rows
                    null_r_dict = {}
                    for c_name in r_col_names:
                        null_r_dict[(r_alias, c_name)] = None
                    combined_row = {**l_row, **null_r_dict}
                    new_joined_rows.append(combined_row)
                    
            joined_rows = new_joined_rows
            
        current_sources.append(right_source_info)
        
    all_sources = current_sources
    
    # If sources produced 0 rows initially (and no rows added), joined_rows is empty.
    # But we need all_sources for column resolution even if joined_rows is empty.
    
    # 2. Validate WHERE clause
    where_pred = q["where"]
    if where_pred:
        w_cols = collect_columns_in_predicate(where_pred)
        for c in w_cols:
            resolve_column_reference(c, all_sources)
            
    # Filter by WHERE
    filtered_rows = []
    for row in joined_rows:
        if where_pred is None:
            filtered_rows.append(row)
        else:
            res = evaluate_predicate(where_pred, row, all_sources)
            if res is True:
                filtered_rows.append(row)
                
    # 3. Grouping & Aggregates
    group_by_ast = q["group_by"] # list of column refs
    items_ast = q["items"]
    having_pred = q["having"]
    order_by_ast = q["order_by"]
    
    # Validate GROUP BY columns
    grouped_cols_resolved = []
    if group_by_ast:
        for col_ref in group_by_ast:
            alias, name, src = resolve_column_reference(col_ref, all_sources)
            grouped_cols_resolved.append((alias, name))
            
    # Check if query is grouped or has aggregates
    has_aggregates = False
    all_exprs = []
    for item in items_ast:
        all_exprs.append(item["expr"])
    if having_pred:
        collect_exprs_in_predicate(having_pred, all_exprs)
    if order_by_ast:
        for ob in order_by_ast:
            if ob["expr"]["type"] != "identifier":
                all_exprs.append(ob["expr"])
                
    for expr in all_exprs:
        if expr["type"] == "aggregate":
            has_aggregates = True
            
    is_grouped_or_agg = (group_by_ast is not None) or has_aggregates
    
    # Validate column references in projection, HAVING, ORDER BY
    # "Raise ValueError for unknown or ambiguous columns even on empty inputs, and for any ungrouped column outside aggregates in projection, HAVING or ordering of a grouped or aggregate query."
    
    for item in items_ast:
        validate_expr_columns(item["expr"], all_sources)
    if having_pred:
        h_cols = collect_columns_in_predicate(having_pred)
        for c in h_cols:
            resolve_column_reference(c, all_sources)
        h_exprs = []
        collect_exprs_in_predicate(having_pred, h_exprs)
        for he in h_exprs:
            validate_expr_columns(he, all_sources)
            
    # Resolve output aliases for ORDER BY
    # "Only ORDER BY sees unique output aliases, which take precedence."
    output_aliases = {}
    for idx, item in enumerate(items_ast):
        if item["alias"]:
            if item["alias"] in output_aliases:
                # Duplicate output alias? In SQL that's allowed or ambiguous, but spec says "unique output aliases, which take precedence".
                pass
            output_aliases[item["alias"]] = item["expr"]
            
    if order_by_ast:
        for ob in order_by_ast:
            e = ob["expr"]
            if e["type"] == "identifier":
                alias_name = e["name"]
                if alias_name in output_aliases:
                    # it refers to output alias
                    pass
                else:
                    # treat as column reference
                    resolve_column_reference({"qualifier": None, "name": alias_name}, all_sources)
            elif e["type"] == "column":
                resolve_column_reference(e["arg"], all_sources)
            elif e["type"] == "aggregate":
                validate_expr_columns(e, all_sources)

    if is_grouped_or_agg:
        # Check ungrouped columns outside aggregates
        # Allowed columns in projection, HAVING, ORDER BY (when not aggregate):
        # Must be among GROUP BY columns.
        allowed_group_cols = set(grouped_cols_resolved) # set of (alias, name)
        
        # Check items
        for item in items_ast:
            check_ungrouped_expr(item["expr"], allowed_group_cols, all_sources)
        if having_pred:
            check_ungrouped_predicate(having_pred, allowed_group_cols, all_sources)
        if order_by_ast:
            for ob in order_by_ast:
                e = ob["expr"]
                if e["type"] == "identifier":
                    alias_name = e["name"]
                    if alias_name in output_aliases:
                        check_ungrouped_expr(output_aliases[alias_name], allowed_group_cols, all_sources)
                    else:
                        col_res = resolve_column_reference({"qualifier": None, "name": alias_name}, all_sources)
                        if (col_res[0], col_res[1]) not in allowed_group_cols:
                            raise ValueError(f"Ungrouped column in ORDER BY: {alias_name}")
                elif e["type"] == "column":
                    col_res = resolve_column_reference(e["arg"], all_sources)
                    if (col_res[0], col_res[1]) not in allowed_group_cols:
                        raise ValueError(f"Ungrouped column in ORDER BY: {e['arg']}")
                elif e["type"] != "aggregate":
                    check_ungrouped_expr(e, allowed_group_cols, all_sources)

    # Form groups
    # "Groups appear in first encounter order. Any aggregate without GROUP BY forms one group even on empty input. Explicit grouping yields one group per observed key."
    groups = OrderedDict() # group_key -> list of rows
    group_keys_order = []
    
    if group_by_ast:
        for row in filtered_rows:
            g_key = tuple(row[(alias, name)] for alias, name in grouped_cols_resolved)
            if g_key not in groups:
                groups[g_key] = []
                group_keys_order.append(g_key)
            groups[g_key].append(row)
        if not group_keys_order and not filtered_rows:
            # If filtered_rows is empty with GROUP BY, groups is empty.
            pass
    else:
        # Form one group (even on empty input if aggregate or without GROUP BY)
        g_key = ()
        groups[g_key] = filtered_rows
        group_keys_order.append(g_key)

    # Evaluate aggregates & rows per group
    # Compute group aggregates
    group_results = []
    
    for g_key in group_keys_order:
        g_rows = groups[g_key]
        group_results.append({
            "key": g_key,
            "rows": g_rows
        })

    # If no GROUP BY and no aggregates (e.g. SELECT a FROM t), each row in filtered_rows is its own result row.
    # If GROUP BY or aggregates, each group produces one result row.
    
    processed_rows = []
    if not is_grouped_or_agg:
        for row in filtered_rows:
            processed_rows.append({"row": row, "group_rows": [row], "group_key": None})
    else:
        for g_res in group_results:
            processed_rows.append({"row": g_res["rows"][0] if g_res["rows"] else {}, "group_rows": g_res["rows"], "group_key": g_res["key"]})

    # Apply HAVING
    having_passed_rows = []
    for pr in processed_rows:
        if having_pred is None:
            having_passed_rows.append(pr)
        else:
            res = evaluate_predicate_with_aggregates(having_pred, pr["group_rows"], all_sources)
            if res is True:
                having_passed_rows.append(pr)
                
    # Projection
    projected_rows = []
    for pr in having_passed_rows:
        proj_vals = []
        for item in items_ast:
            val = evaluate_expr_with_aggregates(item["expr"], pr["group_rows"], all_sources)
            proj_vals.append(val)
        projected_rows.append(tuple(proj_vals))
        
    # DISTINCT
    if q["distinct"]:
        unique_proj = []
        seen = set()
        for row in projected_rows:
            # treating NULLs as equal for grouping and deduplication
            # In Python, None is hashable, so tuple with None can be put in set if all elements are hashable (ints, strings, None are hashable).
            if row not in seen:
                seen.add(row)
                unique_proj.append(row)
        projected_rows = unique_proj

    # ORDER BY
    if order_by_ast:
        # "DISTINCT queries order only by projected values." -> wait, let's check SPEC:
        # "DISTINCT queries order only by projected values." Wait, does that mean DISTINCT queries can only order by projected items (output aliases or projected expressions)? Or does it mean something else?
        # Let's re-read SPEC: "DISTINCT queries order only by projected values."
        # Ah, in SQL (and this spec), if DISTINCT is used, ORDER BY expressions must be expressions in the SELECT list (or output aliases of SELECT items).
        # Let's enforce or check this if DISTINCT is present, or ensure sorting uses order keys.
        if q["distinct"]:
            for ob in order_by_ast:
                e = ob["expr"]
                # Must match one of the output items (either by output alias or matching expr)
                matched_item = False
                for idx, item in enumerate(items_ast):
                    if e["type"] == "identifier" and item["alias"] == e["name"]:
                        matched_item = True
                        break
                    # Also check if expression matches item['expr']
                    if expr_equals(e, item["expr"]):
                        matched_item = True
                        break
                if not matched_item:
                    raise ValueError("DISTINCT queries order only by projected values")

        # Sort projected_rows stably by specified keys
        # Each order key has: expr, direction ("ASC"/"DESC"), nulls ("FIRST"/"LAST" or None)
        # Default: ASC, NULLs last ascending and first descending (i.e. NULLS LAST for ASC, NULLS FIRST for DESC).
        
        # We need to evaluate order keys for each having_passed_row (before projecting, or using projected values / group rows).
        # Wait, order keys can reference columns, aggregates, or output aliases.
        # Let's compute sort keys for each row in having_passed_rows.
        
        sort_evaluations = []
        for pr in having_passed_rows:
            sort_keys = []
            for ob in order_by_ast:
                e = ob["expr"]
                val = eval_order_key_expr(e, pr, items_ast, output_aliases, all_sources)
                
                direction = ob["direction"]
                nulls = ob["nulls"]
                if nulls is None:
                    nulls = "LAST" if direction == "ASC" else "FIRST"
                    
                sort_keys.append((val, direction, nulls))
            sort_evaluations.append((sort_keys, pr))
            
        # Stable sort
        # Python's sort is stable. We need custom sort key or comparison key.
        # Since NULL handling (NULLS FIRST / NULLS LAST) and mixed types (int vs string - though spec says homogeneous per column apart from NULL, but different columns can have int and string),
        # Python raises TypeError when comparing int and str. We must handle comparison safely.
        
        def make_sort_key(eval_item):
            sort_keys, pr = eval_item
            key_tuples = []
            for val, direction, nulls in sort_keys:
                is_null = (val is None)
                # For sorting:
                # If nulls == "FIRST", nulls come before non-nulls.
                # If nulls == "LAST", nulls come after non-nulls.
                # We can return a tuple: (is_null_flag, value_wrapper)
                if nulls == "FIRST":
                    null_rank = 0 if is_null else 1
                else:
                    null_rank = 1 if is_null else 0
                    
                # For non-null values, handle asc/desc and type comparison
                # Direction: ASC -> smaller to larger. DESC -> larger to smaller.
                # To make standard Python sort work, for DESC we can invert or wrap.
                # Also, since int and str might be compared across columns, define safe comparison order: None < int < str (or similar, or python order).
                key_tuples.append((null_rank, val, direction))
            return key_tuples

        # Custom comparison key or cmp_to_key
        from functools import cmp_to_key
        
        def compare_rows(item1, item2):
            keys1, pr1 = item1
            keys2, pr2 = item2
            for (val1, dir1, nulls1), (val2, dir2, nulls2) in zip(keys1, keys2):
                c = compare_values_for_sort(val1, val2, dir1, nulls1)
                if c != 0:
                    return c
            return 0
            
        having_passed_rows.sort(key=cmp_to_key(lambda a, b: compare_rows(
            (eval_order_key_list(a, order_by_ast, items_ast, output_aliases, all_sources), a),
            (eval_order_key_list(b, order_by_ast, items_ast, output_aliases, all_sources), b)
        )))
        
        # Re-project after sorting
        projected_rows = []
        for pr in having_passed_rows:
            proj_vals = []
            for item in items_ast:
                val = evaluate_expr_with_aggregates(item["expr"], pr["group_rows"], all_sources)
                proj_vals.append(val)
            projected_rows.append(tuple(proj_vals))
            
        if q["distinct"]:
            unique_proj = []
            seen = set()
            for row in projected_rows:
                if row not in seen:
                    seen.add(row)
                    unique_proj.append(row)
            projected_rows = unique_proj

    # LIMIT & OFFSET
    offset = q["offset"]
    limit = q["limit"]
    
    if offset:
        projected_rows = projected_rows[offset:]
    if limit is not None:
        projected_rows = projected_rows[:limit]
        
    return projected_rows


# Evaluation Helpers

def evaluate_predicate(pred, row, all_sources):
    ptype = pred["type"]
    if ptype == "op":
        op = pred["op"]
        if op == "AND":
            l = evaluate_predicate(pred["left"], row, all_sources)
            if l is False:
                return False
            r = evaluate_predicate(pred["right"], row, all_sources)
            if r is False:
                return False
            if l is True and r is True:
                return True
            return None # Unknown
        elif op == "OR":
            l = evaluate_predicate(pred["left"], row, all_sources)
            if l is True:
                return True
            r = evaluate_predicate(pred["right"], row, all_sources)
            if r is True:
                return True
            if l is False and r is False:
                return False
            return None # Unknown
        elif op == "NOT":
            val = evaluate_predicate(pred["operand"], row, all_sources)
            if val is True:
                return False
            if val is False:
                return True
            return None
    elif ptype == "comparison":
        l_val = evaluate_operand(pred["left"], row, all_sources)
        r_val = evaluate_operand(pred["right"], row, all_sources)
        if l_val is None or r_val is None:
            return None
        op = pred["op"]
        try:
            if op == "=": return l_val == r_val
            elif op == "!=": return l_val != r_val
            elif op == "<": return l_val < r_val
            elif op == "<=": return l_val <= r_val
            elif op == ">": return l_val > r_val
            elif op == ">=": return l_val >= r_val
        except TypeError:
            return None
    elif ptype == "is_null":
        val = evaluate_operand(pred["operand"], row, all_sources)
        is_n = (val is None)
        if pred["not"]:
            return not is_n
        else:
            return is_n
    elif ptype == "in":
        val = evaluate_operand(pred["operand"], row, all_sources)
        if val is None:
            return None
        literals = pred["literals"]
        matched = False
        any_unknown = False
        for lit in literals:
            if lit is None:
                any_unknown = True
            elif val == lit:
                matched = True
        if matched:
            return not pred["not"] if pred["not"] else True
        if any_unknown:
            return None
        return pred["not"] if pred["not"] else False
    return None

def evaluate_operand(op, row, all_sources):
    if op["type"] == "literal":
        return op["value"]
    elif op["type"] == "expr":
        expr = op["expr"]
        if expr["type"] == "column":
            alias, name, _ = resolve_column_reference(expr["arg"], all_sources)
            return row.get((alias, name))
        elif expr["type"] == "aggregate":
            raise ValueError("Aggregates not allowed in WHERE")
    return None

def evaluate_predicate_with_aggregates(pred, group_rows, all_sources):
    ptype = pred["type"]
    if ptype == "op":
        op = pred["op"]
        if op == "AND":
            l = evaluate_predicate_with_aggregates(pred["left"], group_rows, all_sources)
            if l is False: return False
            r = evaluate_predicate_with_aggregates(pred["right"], group_rows, all_sources)
            if r is False: return False
            if l is True and r is True: return True
            return None
        elif op == "OR":
            l = evaluate_predicate_with_aggregates(pred["left"], group_rows, all_sources)
            if l is True: return True
            r = evaluate_predicate_with_aggregates(pred["right"], group_rows, all_sources)
            if r is True: return True
            if l is False and r is False: return False
            return None
        elif op == "NOT":
            val = evaluate_predicate_with_aggregates(pred["operand"], group_rows, all_sources)
            if val is True: return False
            if val is False: return True
            return None
    elif ptype == "comparison":
        l_val = evaluate_operand_with_aggregates(pred["left"], group_rows, all_sources)
        r_val = evaluate_operand_with_aggregates(pred["right"], group_rows, all_sources)
        if l_val is None or r_val is None:
            return None
        op = pred["op"]
        try:
            if op == "=": return l_val == r_val
            elif op == "!=": return l_val != r_val
            elif op == "<": return l_val < r_val
            elif op == "<=": return l_val <= r_val
            elif op == ">": return l_val > r_val
            elif op == ">=": return l_val >= r_val
        except TypeError:
            return None
    elif ptype == "is_null":
        val = evaluate_operand_with_aggregates(pred["operand"], group_rows, all_sources)
        is_n = (val is None)
        if pred["not"]: return not is_n
        else: return is_n
    elif ptype == "in":
        val = evaluate_operand_with_aggregates(pred["operand"], group_rows, all_sources)
        if val is None: return None
        literals = pred["literals"]
        matched = False
        any_unknown = False
        for lit in literals:
            if lit is None: any_unknown = True
            elif val == lit: matched = True
        if matched: return not pred["not"] if pred["not"] else True
        if any_unknown: return None
        return pred["not"] if pred["not"] else False
    return None

def evaluate_operand_with_aggregates(op, group_rows, all_sources):
    if op["type"] == "literal":
        return op["value"]
    elif op["type"] == "expr":
        return evaluate_expr_with_aggregates(op["expr"], group_rows, all_sources)
    return None

def evaluate_expr_with_aggregates(expr, group_rows, all_sources):
    etype = expr["type"]
    if etype == "column":
        alias, name, _ = resolve_column_reference(expr["arg"], all_sources)
        if not group_rows:
            return None
        return group_rows[0].get((alias, name))
    elif etype == "aggregate":
        func = expr["func"]
        arg = expr["arg"]
        
        if func == "COUNT":
            if arg == "*":
                return len(group_rows)
            else:
                alias, name, _ = resolve_column_reference(arg, all_sources)
                count = 0
                for r in group_rows:
                    v = r.get((alias, name))
                    if v is not None:
                        count += 1
                return count
        else:
            alias, name, _ = resolve_column_reference(arg, all_sources)
            values = []
            for r in group_rows:
                v = r.get((alias, name))
                if v is not None:
                    values.append(v)
            
            if not values:
                return None
                
            if func == "SUM":
                return sum(values)
            elif func == "MIN":
                return min(values)
            elif func == "MAX":
                return max(values)
            elif func == "AVG":
                # "AVG uses true division"
                return sum(values) / len(values)
    return None


# Analysis / Validation helpers

def validate_expr_columns(expr, all_sources):
    if expr["type"] == "column":
        resolve_column_reference(expr["arg"], all_sources)
    elif expr["type"] == "aggregate":
        if expr["arg"] != "*":
            resolve_column_reference(expr["arg"], all_sources)

def collect_exprs_in_predicate(pred, exprs_list):
    if pred["type"] == "op":
        if "left" in pred: collect_exprs_in_predicate(pred["left"], exprs_list)
        if "right" in pred: collect_exprs_in_predicate(pred["right"], exprs_list)
        if "operand" in pred: collect_exprs_in_predicate(pred["operand"], exprs_list)
    elif pred["type"] in ("comparison", "is_null", "in"):
        collect_exprs_in_operand(pred["operand"], exprs_list)
        if pred["type"] == "comparison":
            collect_exprs_in_operand(pred["right"], exprs_list)

def collect_exprs_in_operand(op, exprs_list):
    if op["type"] == "expr":
        exprs_list.append(op["expr"])

def check_ungrouped_expr(expr, allowed_group_cols, all_sources):
    if expr["type"] == "column":
        alias, name, _ = resolve_column_reference(expr["arg"], all_sources)
        if (alias, name) not in allowed_group_cols:
            raise ValueError(f"Ungrouped column: {alias}.{name}")
    elif expr["type"] == "aggregate":
        if expr["arg"] != "*":
            resolve_column_reference(expr["arg"], all_sources)

def check_ungrouped_predicate(pred, allowed_group_cols, all_sources):
    exprs = []
    collect_exprs_in_predicate(pred, exprs)
    for e in exprs:
        check_ungrouped_expr(e, allowed_group_cols, all_sources)
    cols = collect_columns_in_predicate(pred)
    for c in cols:
        alias, name, _ = resolve_column_reference(c, all_sources)
        if (alias, name) not in allowed_group_cols:
            raise ValueError(f"Ungrouped column in predicate: {alias}.{name}")

def expr_equals(e1, e2):
    if e1["type"] != e2["type"]:
        return False
    if e1["type"] == "column":
        return e1["arg"] == e2["arg"]
    if e1["type"] == "aggregate":
        return e1["func"] == e2["func"] and e1["arg"] == e2["arg"]
    if e1["type"] == "identifier":
        return e1["name"] == e2["name"]
    return False

def eval_order_key_expr(e, pr, items_ast, output_aliases, all_sources):
    if e["type"] == "identifier":
        name = e["name"]
        if name in output_aliases:
            expr = output_aliases[name]
            return evaluate_expr_with_aggregates(expr, pr["group_rows"], all_sources)
        else:
            col_ref = {"qualifier": None, "name": name}
            alias, col_name, _ = resolve_column_reference(col_ref, all_sources)
            if not pr["group_rows"]:
                return None
            return pr["group_rows"][0].get((alias, col_name))
    elif e["type"] == "column":
        alias, col_name, _ = resolve_column_reference(e["arg"], all_sources)
        if not pr["group_rows"]:
            return None
        return pr["group_rows"][0].get((alias, col_name))
    elif e["type"] == "aggregate":
        return evaluate_expr_with_aggregates(e, pr["group_rows"], all_sources)
    return None

def eval_order_key_list(pr, order_by_ast, items_ast, output_aliases, all_sources):
    sort_keys = []
    for ob in order_by_ast:
        e = ob["expr"]
        val = eval_order_key_expr(e, pr, items_ast, output_aliases, all_sources)
        direction = ob["direction"]
        nulls = ob["nulls"]
        if nulls is None:
            nulls = "LAST" if direction == "ASC" else "FIRST"
        sort_keys.append((val, direction, nulls))
    return sort_keys

def compare_values_for_sort(val1, val2, direction, nulls):
    is_n1 = (val1 is None)
    is_n2 = (val2 is None)
    
    if nulls == "FIRST":
        if is_n1 and not is_n2: return -1
        if not is_n1 and is_n2: return 1
    else: # LAST
        if is_n1 and not is_n2: return 1
        if not is_n1 and is_n2: return -1
        
    if is_n1 and is_n2:
        return 0
        
    # Compare non-null values
    # "Strings compare by code point."
    # Handle int vs str if ever mixed, but spec says homogeneous per column apart from NULL.
    try:
        if val1 < val2:
            res = -1
        elif val1 > val2:
            res = 1
        else:
            res = 0
    except TypeError:
        # Fallback type comparison string vs int representation or type name
        if type(val1).__name__ < type(val2).__name__:
            res = -1
        elif type(val1).__name__ > type(val2).__name__:
            res = 1
        else:
            res = 0
            
    if direction == "DESC":
        res = -res
    return res
