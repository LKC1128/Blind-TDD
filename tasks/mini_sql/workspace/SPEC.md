# In-memory SQL

Implement execute_sql(query, tables) in solution.py with Python stdlib, without delegating to sqlite3 or another query engine. Return a list of tuples in projection order. Leave inputs unchanged. tables maps lowercase table names to (column_names, rows), both lists, rows being tuples in schema order. Values are None (NULL), integers and strings, homogeneous per column apart from NULL. Inputs use compatible types and numeric SUM/AVG.

Grammar (brackets optional, braces repeat, list means comma-separated)

    SELECT [DISTINCT] item-list FROM source
      { (INNER | LEFT [OUTER]) JOIN source ON predicate }
      [WHERE predicate] [GROUP BY column-list] [HAVING predicate]
      [ORDER BY key-list] [LIMIT unsigned] [OFFSET unsigned]
    source = table [AS alias]
    item = expr [AS alias]
    expr = column | COUNT(*) | (COUNT|SUM|AVG|MIN|MAX)(column)
    column = [qualifier.]name
    key = (expr | output_alias) [ASC|DESC] [NULLS FIRST|NULLS LAST]

Keywords and names are case insensitive ASCII, identifiers start with a letter and use letters, digits and underscore. Arbitrary token whitespace. Predicates use parentheses and NOT, AND, OR in decreasing precedence below atomic tests. Tests compare operands with = <> != < <= > >=, or use operand IS [NOT] NULL or operand [NOT] IN (literal-list). Operands are expressions or literals (signed decimal integer, NULL, single quoted string with doubled quote escape). Aggregates only in projection, HAVING or ordering. Only ORDER BY sees unique output aliases, which take precedence. Table aliases replace original names. Raise ValueError for unknown or ambiguous columns even on empty inputs, and for any ungrouped column outside aggregates in projection, HAVING or ordering of a grouped or aggregate query. Otherwise inputs follow this grammar. ON sees sources through its join.

Join left to right in nested input order, NULL-extending unmatched left rows on left joins. ON, WHERE and HAVING retain only TRUE. Comparisons involving NULL yield UNKNOWN, IN is an OR of equalities. NOT preserves UNKNOWN, FALSE dominates AND and TRUE dominates OR, otherwise an unknown operand gives UNKNOWN.

Filter before grouping. Groups appear in first encounter order. Any aggregate without GROUP BY forms one group even on empty input. Explicit grouping yields one group per observed key. COUNT(*) counts rows, all column aggregates ignore NULL, empty values give zero for COUNT and NULL otherwise. AVG uses true division. Apply HAVING then projection then stable DISTINCT, treating NULLs as equal for grouping and deduplication. Stable sort lexicographically by specified keys (default ASC, NULLs last ascending and first descending), preserving encounter order on ties or absent ordering. Strings compare by code point. DISTINCT queries order only by projected values. Skip OFFSET rows then take LIMIT if given.
