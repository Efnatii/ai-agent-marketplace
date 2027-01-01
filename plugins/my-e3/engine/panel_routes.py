"""Certificates for the emitted state only. No contact or source is toggled."""
from collections import defaultdict

import networkx as nx

from .common import ensure


class ActiveRoutes:
    """A physical pole is compulsory if all paths from any live source pass through it.

    Use a separate vertex for every *physical* arc, sharing that vertex across
    the two directions of a metallic contact. Two parallel contacts with the
    same end nodes remain distinct. One-way components stay directed.
    """
    def __init__(self, graph, starts, arcs):
        self.starts=set(starts)
        root=object()
        split=nx.DiGraph()
        split.add_node(root)
        split.add_edges_from((root,pin) for pin in self.starts)
        self.arc={a['id']:a for a in arcs}
        ensure(len(self.arc)==len(arcs),'Повтор идентификатора проводящего элемента')
        self.kinds=defaultdict(set)
        for u,v,k in graph.edges(keys=True):
            a=self.arc[k]
            ensure({a['left'],a['right']}=={u,v},'Разошлись концы проводящего элемента')
            edge=('arc',k)
            split.add_edge(u,edge)
            split.add_edge(edge,v)
            self.kinds[a['device']].add(k)
        self.parent=nx.immediate_dominators(split,root)
        self.start=root

    def mandatory(self,pin):
        """Return the ordered list of indispensable poles and links."""
        links=[]
        while pin!=self.start and pin in self.parent:
            if isinstance(pin,tuple):links.append(pin[1])
            pin=self.parent[pin]
        return links[::-1]

    def through(self,device,terminals):
        rows=[]
        for terminal in terminals:
            ids=[k for k in self.mandatory(terminal) if k in self.kinds.get(device,())]
            rows.append(dict(terminal=terminal,on=terminal in self.parent,
                             required=ids,passed=len(ids)==1))
        poles=[k for r in rows for k in r['required']]
        return dict(device=device,terminals=rows,passed=bool(rows) and
                    all(r['passed'] for r in rows) and len(set(poles))==len(rows))

    @classmethod
    def for_network(cls,net):
        from .panel_flow import propagate
        roots=set()
        state,graph=propagate(net,excitations=roots)
        return state,graph,cls(graph,roots,net['arcs'])
