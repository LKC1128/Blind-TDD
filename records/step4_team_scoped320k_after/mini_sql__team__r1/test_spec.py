import pytest
from solution import execute_sql

def test_basic_select():
    tables = {
        'users': (['id', 'name'], [(1, 'Alice'), (2, 'Bob')])
    }
    res = execute_sql("SELECT name FROM users", tables)
    assert res == [('Alice',), ('Bob',)]

def test_where_clause():
    tables = {
        'users': (['id', 'name', 'age'], [(1, 'Alice', 25), (2, 'Bob', 30), (3, 'Charlie', 25)])
    }
    res = execute_sql("SELECT name FROM users WHERE age = 25", tables)
    assert res == [('Alice',), ('Charlie',)]

def test_aggregates_group_by():
    tables = {
        'sales': (['category', 'amount'], [('fruit', 10), ('fruit', 20), ('veg', 5), ('veg', 15)])
    }
    res = execute_sql("SELECT category, SUM(amount), COUNT(*) FROM sales GROUP BY category ORDER BY category", tables)
    assert res == [('fruit', 30, 2), ('veg', 20, 2)]

def test_join_and_alias():
    tables = {
        'users': (['id', 'name'], [(1, 'Alice'), (2, 'Bob')]),
        'orders': (['user_id', 'item'], [(1, 'Book'), (2, 'Pen')])
    }
    res = execute_sql("SELECT u.name, o.item FROM users AS u JOIN orders AS o ON u.id = o.user_id", tables)
    assert res == [('Alice', 'Book'), ('Bob', 'Pen')]

def test_error_unknown_column():
    tables = {
        'users': (['id', 'name'], [(1, 'Alice')])
    }
    with pytest.raises(ValueError):
        execute_sql("SELECT nonexistent FROM users", tables)

def test_distinct_and_order_by():
    tables = {
        'items': (['val'], [(2,), (1,), (2,), (None,), (1,)])
    }
    res = execute_sql("SELECT DISTINCT val FROM items ORDER BY val DESC NULLS LAST", tables)
    assert res == [(2,), (1,), (None,)]

def test_left_join():
    tables = {
        'dept': (['id', 'name'], [(1, 'HR'), (2, 'Eng')]),
        'emp': (['dept_id', 'ename'], [(1, 'Alice'), (3, 'Bob')])
    }
    res = execute_sql("SELECT d.name, e.ename FROM dept AS d LEFT JOIN emp AS e ON d.id = e.dept_id ORDER BY d.id", tables)
    assert res == [('HR', 'Alice'), ('Eng', None)]

def test_having_and_aggregates():
    tables = {
        'scores': (['team', 'score'], [('A', 80), ('A', 90), ('B', 70), ('B', 60), ('B', 85)])
    }
    res = execute_sql("SELECT team, AVG(score) AS avg_s FROM scores GROUP BY team HAVING AVG(score) > 75 ORDER BY team", tables)
    assert res == [('A', 85.0)]

def test_limit_offset():
    tables = {
        'nums': (['n'], [(1,), (2,), (3,), (4,), (5,)])
    }
    res = execute_sql("SELECT n FROM nums ORDER BY n LIMIT 2 OFFSET 2", tables)
    assert res == [(3,), (4,)]

def test_error_ungrouped():
    tables = {
        't': (['a', 'b'], [(1, 10), (2, 20)])
    }
    with pytest.raises(ValueError):
        execute_sql("SELECT a, SUM(b) FROM t", tables)
