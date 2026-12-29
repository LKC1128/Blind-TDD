import pytest
from solution import execute_sql

def test_basic_select():
    tables = {
        'users': (['id', 'name'], [(1, 'Alice'), (2, 'Bob')])
    }
    res = execute_sql("SELECT name FROM users", tables)
    assert res == [('Alice',), ('Bob',)]

def test_distinct():
    tables = {
        'items': (['category'], [('A',), ('B',), ('A',)])
    }
    res = execute_sql("SELECT DISTINCT category FROM items", tables)
    assert sorted(res) == [('A',), ('B',)]

def test_where_clause():
    tables = {
        'nums': (['val'], [(1,), (2,), (3,), (4,)])
    }
    res = execute_sql("SELECT val FROM nums WHERE val > 2", tables)
    assert res == [(3,), (4,)]

def test_joins():
    tables = {
        'users': (['id', 'name'], [(1, 'Alice'), (2, 'Bob')]),
        'orders': (['user_id', 'item'], [(1, 'Book'), (3, 'Pen')])
    }
    # Inner join
    res = execute_sql("SELECT users.name, orders.item FROM users JOIN orders ON users.id = orders.user_id", tables)
    assert res == [('Alice', 'Book')]
    
    # Left join
    res = execute_sql("SELECT users.name, orders.item FROM users LEFT JOIN orders ON users.id = orders.user_id", tables)
    assert res == [('Alice', 'Book'), ('Bob', None)]

def test_group_by_and_aggregates():
    tables = {
        'sales': (['cat', 'amount'], [('Fruit', 10), ('Fruit', 20), ('Veg', 15)])
    }
    res = execute_sql("SELECT cat, SUM(amount), COUNT(*) FROM sales GROUP BY cat", tables)
    # Check groups in first encounter order (Fruit then Veg)
    assert set(res) == {('Fruit', 30, 2), ('Veg', 15, 1)}

def test_having():
    tables = {
        'sales': (['cat', 'amount'], [('Fruit', 10), ('Fruit', 20), ('Veg', 15)])
    }
    res = execute_sql("SELECT cat, SUM(amount) FROM sales GROUP BY cat HAVING SUM(amount) > 15", tables)
    assert res == [('Fruit', 30)]

def test_order_by_limit_offset():
    tables = {
        'nums': (['val'], [(5,), (1,), (3,), (2,), (4,)])
    }
    res = execute_sql("SELECT val FROM nums ORDER BY val DESC LIMIT 2 OFFSET 1", tables)
    assert res == [(4,), (3,)]

def test_null_handling_and_is_null():
    tables = {
        'data': (['id', 'val'], [(1, None), (2, 5), (3, None)])
    }
    res = execute_sql("SELECT id FROM data WHERE val IS NULL", tables)
    assert res == [(1,), (3,)]

def test_in_operator():
    tables = {
        'data': (['val'], [(1,), (2,), (3,)])
    }
    res = execute_sql("SELECT val FROM data WHERE val IN (1, 3)", tables)
    assert res == [(1,), (3,)]

def test_error_unknown_column():
    tables = {
        't': (['a'], [(1,)])
    }
    with pytest.raises(ValueError):
        execute_sql("SELECT b FROM t", tables)

def test_error_ungrouped_column():
    tables = {
        't': (['a', 'b'], [(1, 2), (1, 3)])
    }
    with pytest.raises(ValueError):
        execute_sql("SELECT a, b FROM t GROUP BY a", tables)
