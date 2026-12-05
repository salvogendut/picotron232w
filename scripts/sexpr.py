"""Small lossless atom/string reader for the KiCad s-expressions used here."""
import json,re
class A(str): pass
def parse(s):
    ts=iter(re.findall(r'"(?:\\.|[^"\\])*"|[()]|[^\s()]+',s))
    def p(t):
        if t=='(':
            a=[]
            for t in ts:
                if t==')':return a
                a.append(p(t))
            raise ValueError('Unterminated s-expression')
        return json.loads(t) if t.startswith('"') else A(t)
    return p(next(ts))
def dump(a):
    if isinstance(a,list):return '('+' '.join(dump(x) for x in a)+')'
    return str(a) if isinstance(a,A) else json.dumps(a)
def nodes(a,k):return [x for x in a if isinstance(x,list) and x and x[0]==k]
def node(a,k):return next((x for x in a if isinstance(x,list) and x and x[0]==k),None)
