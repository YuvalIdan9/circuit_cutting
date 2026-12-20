# provide a nice plot of the digraph

from typing import Dict, List, Tuple
import logging
logger = logging.getLogger(__name__)

import networkx as nx
import matplotlib.pyplot as plt
# import pygraphviz as pgv
from networkx.drawing.nx_agraph import graphviz_layout, to_agraph

def get_graphviz_pos(G: nx.DiGraph) -> Dict[int, Tuple[int,int]]:
    input_nodes = []
    output_nodes = []
    for node in G.nodes:
        if G.in_degree(node) == 0:
            input_nodes.append(node)
        if G.out_degree(node) == 0:
            output_nodes.append(node)

    A = to_agraph(G)

    sink_subgraph = A.add_subgraph(output_nodes, rank='same')
    source_subgraph = A.add_subgraph(input_nodes, rank='same')
 
    # Set general graph attributes
    A.graph_attr.update({'rankdir': 'LR', 'size': '10,10!', 'margin': '1.5', 'splines': 'false'})

    # Generate layout and draw graph
    A.layout(prog='dot')

    # Extract the positions
    positions = {}
    for node in A.nodes():
        # Extract the position attribute
        pos = A.get_node(node).attr['pos']
        # Convert the position string to a tuple of floats
        x, y = map(float, pos.split(','))
        positions[int(node)] = (x, y)
    
    return positions

COLOR_LIST = [
    'red', 'green', 'blue', 'magenta', 'purple'
]

def plot_graph(G: nx.DiGraph, name: str, node_partition: Dict[int, int] = {}) -> None:
    # pos = compute_pos_by_topo_sort(G)
    pos = get_graphviz_pos(G)
    fig = plt.figure(figsize=(10, 10))
    fig.canvas.manager.set_window_title(name)

    labels = {node: data['name'] for node, data in G.nodes(data=True)}

    edge_labels = {}
    for u, v, x in G.edges:
        if (u,v) in edge_labels:
            if edge_labels[(u,v)] == "":
                edge_labels[(u,v)] = 2
            else:
                edge_labels[(u,v)] += 1
        else:
            edge_labels[(u,v)] = ""

    edge_labels = {(u, v): f'{count}' for (u, v), count in edge_labels.items()}

    if len(node_partition) > 0:
        colors = []
        for node in range(G.number_of_nodes()):
            colors.append(COLOR_LIST[node_partition[node]])

        edge_colors = []
        
        for u, v, x in G.edges:
            if node_partition[u] != node_partition[v]:
                edge_colors.append('orange')
            else:
                edge_colors.append('black')
    else:
        colors = 'skyblue'
        edge_colors = 'black'

    nx.draw_networkx_edge_labels(G, pos, edge_labels=edge_labels)
    nx.draw(G, pos, 
            labels=labels, 
            with_labels=True, 
            node_size=900, node_color=colors, edge_color=edge_colors, 
            font_size=10, font_color="black", 
            arrowstyle='-|>', arrowsize=20)
    plt.title(name)
    plt.show()

    