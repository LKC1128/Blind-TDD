from copy import deepcopy
import pytest
from solution import execute_sql

T = dict(a=(['id','g','x'], [(1,'b',2),(2,'a',None),(3,'b',4),(4,None,2),(None,None,None)]),
         b=(['id','v'], [(1,5),(1,None),(3,7),(None,9)]),
         z=(['id','v'], []), words=(['s'], [("it's AND",),('A',)]))

@pytest.mark.parametrize('sql,want', [
    ("select id from a", [(1,),(2,),(3,),(4,),(None,)]),
    ("select s from words where s = 'it''s AND'", [("it's AND",)]),
    ("select id from a where not (x=2 or g='a')", [(3,)]),
    ("select id from a where x not in (4,null)", []),
    ("select id from a where x in (null,2) or x>3 and id!=3", [(1,),(4,)]),
    ("select id from a where not (x<>2 and id<3)", [(1,),(3,),(4,)]),
    ("select id from a where x is null and id is not null", [(2,)]),
    ("SELECT A.id,v FROM a INNER JOIN b ON a.id=b.id", [(1,5),(1,None),(3,7)]),
    ("select t.id,v from a as t left outer join b as u on t.id=u.id and v>=6 where v is null", [(1,None),(2,None),(4,None),(None,None)]),
    ("select a.id,b.v,z.v from a left join b on a.id=b.id left join z on z.id=b.id where a.id=1", [(1,5,None),(1,None,None)]),
    ("select g,count(*),count(v),sum(v) from a left join b on a.id=b.id group by g", [('b',3,2,12),('a',1,0,None),(None,2,0,None)]),
    ("select count(*),count(v),sum(v),avg(v),min(v),max(v) from z", [(0,0,None,None,None,None)]),
    ("select count(*) from z group by id", []),
    ("select count(*) from a where x<-1 having count(x)=0", [(0,)]),
    ("select g,avg(x) as m from a group by g having sum(x)>1 order by m desc", [('b',3.0),(None,2.0)]),
    ("select g from a group by g having not(sum(x)=6)", [(None,)]),
    ("select distinct x from a order by x desc", [(None,),(4,),(2,)]),
    ("select distinct g,x from a order by g nulls first,x desc nulls last limit 3 offset 1", [(None,None),('a',None),('b',4)]),
    ("select id from a order by x desc nulls last,id desc offset 2", [(1,),(None,),(2,)]),
    ("select x as id from a order by id limit 2", [(2,),(2,)]),
    ("select id from a limit 0", []),
    ("select min(x),max(x),avg(x) from a", [(2,4,8/3)]),
    ("select g,x,count(*) from a group by g,x having count(*)>=1 order by x limit 2", [('b',2,1),(None,2,1)]),
])
def test_query(sql,want):
    data = deepcopy(T)
    assert execute_sql(sql,data) == want
    assert data == T

@pytest.mark.parametrize('sql', [
    "select id from a inner join z on a.id=z.id",
    "select a.id from a as t", "select missing from z",
    "select x,count(*) from a", "select x from a group by g",
    "select g from a group by g having id>2",
    "select count(*) from z order by id",
    "select a.id from a left join b on id=b.id",
])
def test_binding(sql):
    with pytest.raises(ValueError):
        execute_sql(sql,deepcopy(T))
