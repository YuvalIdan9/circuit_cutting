# load/save grapg from file

from typing import Dict

import logging
logger = logging.getLogger(__name__)

import networkx as nx

def load_graph(file_name: str) -> nx.DiGraph:
    line_num = 0
    vertex_by_name: Dict[str, int] = {}
    name_by_vertex: Dict[int, str] = {}

    G = nx.MultiDiGraph()

    with open(file_name) as file:
        for line in file:
            line_num += 1
            if len(line) == 0 or line.startswith("#"):
                continue

            fields = line.split()
            if len(fields) < 3:
                logger.warning(f"skipping line: {line_num} with < 3 fields")
                continue 
            n1: str = fields[0]
            if n1 in vertex_by_name:
                u =  vertex_by_name[n1]
            else:
                u = len(vertex_by_name)
                vertex_by_name[n1] = u
                name_by_vertex[u] = n1

            n2: str = fields[1]
            if n2 in vertex_by_name:
                v = vertex_by_name[n2]
            else:
                v = len(vertex_by_name)
                vertex_by_name[n2] = v
                name_by_vertex[v] = n2

            G.add_edge(u, v)
        file.close()
        nx.set_node_attributes(G, name_by_vertex, 'name')
    return G
