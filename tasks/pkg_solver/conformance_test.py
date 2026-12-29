from copy import deepcopy
import pytest
from solution import resolve

L,M,H='1.0.0','2.0.0','10.0.0'
def pkg(req=None,ban=None,virt=None):
    return dict(requires=req or {},conflicts=ban or {},provides=virt or {})

@pytest.mark.parametrize('constraint,version',[
    ('*',H),('>=1.0.0, <10.0.0, !=2.0.0',L),('>1.0.0,<=2.0.0',M),
    ('==1.0.0',L),('^1.0.0','1.9.0'),('^0.2.1','0.2.9'),
    ('^0.0.1','0.0.1'),('^0.0.0','0.0.0'),
])
def test_ranges(constraint,version):
    versions=[L,M,H,'0.0.1','0.0.2','0.0.0','0.2.9','0.3.0']
    if constraint.startswith('^1'):
        versions.append('1.9.0')
    assert resolve({'p':dict.fromkeys(versions,{})},{'p':constraint})=={'p':version}

P={L:{},M:{}}
V={'v':'*'}
@pytest.mark.parametrize('registry,roots,want',[
    ({'a':P},{},{}),
    ({},{'missing':'*'},None),
    ({'a':{M:pkg({'b':'*'}),L:{}},'b':P},{'a':'*'},{'a':M,'b':M}),
    ({'a':{M:pkg({'b':'*'}),L:{}},'b':{L:pkg({'bad':'*'})}},{'a':'*'},{'a':L}),
    ({'a':{L:pkg({'a':'*'})}},{'a':'*'},{'a':L}),
    ({'a':{M:pkg({'b':'*'}),L:pkg({'b':'*'})},'b':{L:pkg({'a':'<2.0.0'})}},{'a':'*'},{'a':L,'b':L}),
    ({'a':{M:pkg({'a':'<2.0.0'})}},{'a':'*'},None),
    ({'a':{M:pkg({'c':'>=2.0.0'}),L:pkg({'c':'*'})},'b':{L:pkg({'c':'<2.0.0'})},'c':P},{'b':'*','a':'*'},{'a':L,'b':L,'c':L}),
    ({'a':{M:pkg(ban={'b':'>=2.0.0'}),L:{}},'b':P},{'b':'*','a':'*'},{'a':M,'b':L}),
    ({'a':P,'b':{M:pkg(ban={'a':'==2.0.0'})}},{'a':'*','b':'*'},{'a':L,'b':M}),
    ({'a':{H:pkg(virt={'v':L})},'b':{L:pkg(virt={'v':M})}},V,{'b':L}),
    ({'b':{H:pkg(virt={'v':M})},'a':{L:pkg(virt={'v':M}),M:pkg(virt={'v':M})}},V,{'a':M}),
    ({'a':{L:pkg(virt={'v':L})},'b':{M:pkg(virt={'v':H})}},{'v':'*','a':'*'},{'a':L}),
    ({'a':{L:pkg({'bad':'*'},virt={'v':H})},'b':{M:pkg(virt={'v':L})}},V,{'b':M}),
    ({'a':{L:pkg(virt={'v':H})},'b':{M:pkg(virt={'v':L})},'z':{L:pkg(ban={'v':'>=2.0.0'})}},{'v':'*','z':'*'},{'b':M,'z':L}),
    ({'a':{L:pkg({'v':'>=2.0.0'},virt={'v':L})},'b':{L:pkg(virt={'v':H})}},{'a':'*'},{'a':L,'b':L}),
    ({'a':{L:pkg(virt={'v':L}),M:pkg(virt={'v':H})}},{'a':'==1.0.0','v':'>=2.0.0'},None),
    ({'a':{L:pkg({'v':'*'})},'b':{L:pkg(virt={'v':L})},'c':{L:pkg(virt={'v':H})}},{'a':'*','b':'*'},{'a':L,'b':L}),
])
def test_graph(registry,roots,want):
    args=deepcopy((registry,roots))
    if want is None:
        with pytest.raises(ValueError):
            resolve(*args)
    else:
        assert resolve(*args)==want
    assert args==(registry,roots)
