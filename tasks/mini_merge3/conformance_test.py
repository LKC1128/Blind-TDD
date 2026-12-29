import pytest
from solution import merge3

def lines(s):
    return ''.join(c+'\n' for c in s)

def block(a,b):
    return '<<<<<<< OURS\n'+lines(a)+'=======\n'+lines(b)+'>>>>>>> THEIRS\n'

@pytest.mark.parametrize('base,left,right,want',[
    ('','','',''),('abc','abc','abc','abc'),('abc','ac','abc','ac'),
    ('abc','ac','ac','ac'),('ab','axb','axb','axb'),('ab','xb','ay','xy'),
    ('abc','ac','aby','ay'),('abc','axbc','ayc','axyc'),
    ('abc','axbc','ybc','yxbc'),('abc','xbc','aby','xby'),
    ('abc','xby','xbz','xb'+block('y','z')),
    ('ab','axb','ayb','a'+block('x','y')+'b'),
    ('abc','ac','axc','a'+block('','x')+'c'),
    ('abcd','ad','abxcd','a'+block('','bxc')+'d'),
    ('abcd','xd','ay',block('xd','ay')),
    ('abcde','axcze','aye','a'+block('xcz','y')+'e'),
    ('abc','apxqc','apyqc','ap'+block('x','y')+'qc'),
    ('','pxq','pq','p'+block('x','')+'q'),
    ('abc','xby','ubv',block('x','u')+'b'+block('y','v')),
    ('a'*230,'x'+'a'*230,'a'*230+'y','x'+'a'*230+'y'),
])
def test_regions(base,left,right,want):
    expected = ''.join(lines(c) if c.islower() else c for c in want) if '<' not in want else want
    if '<' in want:
        import re
        expected = re.sub(r'(^|\n)([a-z]+)(?=<<<<<<<|$)',lambda m:m[1]+lines(m[2]),want)
    assert merge3(*map(lines,(base,left,right))) == (expected,'<' in want)

@pytest.mark.parametrize('base,left,right,want', [
    ('x','x','y','y'),('x\n','x','x','x'),('','a','', 'a'),
    ('a\nb','x\nb','a\ny','x\ny'),('a','a\n','a','a\n'),
])
def test_exact(base,left,right,want):
    assert merge3(base,left,right)==(want,False)

def test_diff3():
    assert merge3('old','p\nx\nq','p\ny\nq',ours_label='L',theirs_label='R',base_label='ancestor') == (
        'p\n<<<<<<< L\nx\n||||||| ancestor\nold\n=======\ny\n>>>>>>> R\nq',True)

def test_unterminated_insertions():
    assert merge3('','left','right',base_label='B') == (
        '<<<<<<< OURS\nleft\n||||||| B\n=======\nright\n>>>>>>> THEIRS\n',True)
