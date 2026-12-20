#!/usr/bin/env python3

# given a dot file describing quantum log analyze the trap128 and related spst to DOWN
# provide time of event based on trap and also create histogram of
# time between events.


from typing import Tuple, Dict, List, Hashable
import argparse
import re
import logging
logger = logging.getLogger(__name__)

import networkx as nx
from z3 import Int, Bool, Solver, Optimize, Implies, Not, And, Or, Sum, If, sat, ModelRef, ArithRef, BoolRef
# from z3 import *

from plot import plot_graph
from load_store import load_graph

def print_solution(g: nx.DiGraph, num_n: int, 
                   node_partition: List[ArithRef],
                   count_PIs: List[ArithRef],
                   count_SIs: List[ArithRef],
                   root: List[List[BoolRef]],
                   dist: List[List[ArithRef]],
                   model: ModelRef) -> Dict[int, int]:
    
    partition_nodes: Dict[int, List[int]] = {}
    node_partition_res: Dict[int, int] = {}
    for i in range(num_n):
        p = model[node_partition[i]].as_long()
        node_partition_res[i] = p
        if p in partition_nodes:
            partition_nodes[p].append(i)
        else:
            partition_nodes[p] = [i] #He opens new partition.

    for p in partition_nodes:
        print(f"Partition: {p}")
        print(f" has {model[count_PIs[p]]} nodes with no predecessors")
        print(f" has {model[count_SIs[p]]} edges with different node_partition") # this is the cutted edge.

        for i in range(num_n):
            if model[node_partition[i]] == p:
                if model[root[p][i]]:
                    print(f" node:{i} name: {g.nodes[i]['name']} dist: {model[dist[p][i]]} ROOT")
                else:
                    print(f" node:{i} name: {g.nodes[i]['name']} dist: {model[dist[p][i]]}")

    return node_partition_res

def opt_partition(g: nx.DiGraph, max_qb: int, num_p: int, no_in_out:bool) -> Dict[int, int]:
    s = Optimize()

    # Extract some of the graph properties
    num_n = len(list(g.nodes))
    logger.info(f" Found {num_n} nodes")

    in_by_index: Dict[int, Hashable] = {}
    input_nodes: List[int] = []
    for n in g.nodes:
        if len(list(g.predecessors(n))) == 0:
            name = g.nodes[n].get('name')
            if not re.match("^I[0-9]+$", name):
                raise RuntimeError(f"Input node: {name} must be named I<num>")
            in_by_index[int(name[1:])] = n
            input_nodes.append(n)
    logger.info(f" {len(input_nodes)} inputs: {input_nodes}")

    out_by_index: Dict[int, Hashable] = {}
    output_nodes: List[int] = []
    for n in g.nodes:
        if len(list(g.successors(n))) == 0:
            name = g.nodes[n].get('name')
            if not re.match("^O[0-9]+$", name):
                raise RuntimeError(f"output node: {name} must be named O<num>")
            out_by_index[int(name[1:])] = n
            output_nodes.append(n)
    logger.info(f" {len(output_nodes)} inputs: {output_nodes}")

    # check we have same number of in and out nodes:
    if len(in_by_index) != len(out_by_index):
        raise RuntimeError(f"different number of I and O nodes: {len(in_by_index)} / {len(out_by_index)}")
    
    # Define variables for each node's partition (0 to num_p-1)
    node_partition = [Int(f'node_part{i}') for i in range(num_n)]

    # Range of the partition values are 0 to num_p-1
    for p in node_partition:
        s.add(p >= 0, p < num_p)

    # Define variables for each partition's number of primary inputs
    count_PIs = [Int(f'part_num_pis{i}') for i in range(num_p)]

    # We constrain the count to be [0, max_qb]
    for c in count_PIs:
        s.add(c >= 0, c <= max_qb)

    # Define variables for each partition's number of meter inputs
    count_SIs = [Int(f'n_split{i}') for i in range(num_p)]

    # We constrain the count to be [0, max_qb]
    for c in count_SIs:
        s.add(c >= 0, c <= max_qb)

    # Count the number of inputs of each partition
    # a. Nodes with no predecessors (input nodes)
    for p in range(num_p):
        s.add(count_PIs[p] == Sum([If(node_partition[n] == p, 1, 0) for n in input_nodes]))

    # b. Edges crossing partitions should be counted on the arrow side partition as inputs too
    for p in range(num_p):
        s.add(count_SIs[p] == Sum([If(And(node_partition[u] != node_partition[v], node_partition[v] == p), 
                                      1, 0) for u, v, x in g.edges]))

    # Ensure the total number of inputs for each partition is less than or equal to max_qb
    # and at least 1 
    for p in range(num_p):
        s.add(count_PIs[p] + count_SIs[p] <= max_qb, count_PIs[p] + count_SIs[p] > 0)

    # Define the objective to minimize the total count_SIs
    total_SIs = Int('total_SIs')
    s.add(total_SIs == Sum([count_SIs[p] for p in range(num_p)]))
    s.minimize(total_SIs)

    for i in input_nodes:
        for j in g.successors(i):
            s.add(node_partition[i] == node_partition[j])

    for i in output_nodes:
        for j in g.predecessors(i):
            s.add(node_partition[i] == node_partition[j])

    # new constraint: each partition must have at least one Qbit in and out ports
    if not no_in_out:
        for p in range(num_p):
            s.add(
                Or([And(node_partition[in_by_index[idx]] == p, 
                        node_partition[out_by_index[idx]] == p)
                        for idx in in_by_index]))
    
    # Partition is connected constraints
    #
    # for each partition p:
    #  - only consider nodes with node_partition == p
    #  - select a single root for each partition
    #  - root has distance of 0 to itself and is in the tree, other has distance > 1
    #  - two nodes in the partition connected by an edge cannot have distance difference > 1
    #  - a node with distance d must have at least one neighbor of distance d-1

    root = [[Bool(f"root_{p}_{i}") for i in range(num_n)] for p in range(num_p)]
    distance = [[Int(f"distance_{p}_{v}") for v in range(num_n)] for p in range(num_p)]

    for p in range(num_p):
        for v in range(num_n):
            s.add(distance[p][v] >= 0)
            s.add(distance[p][v] < num_n)

        # A single root for this partition
        s.add(Sum([If(And(node_partition[v] == p, root[p][v]), 1, 0) for v in range(num_n)]) == 1)
        
        # Set the distance of the root to 0 and others to > 0
        s.add([Implies(And(node_partition[v] == p, root[p][v]), distance[p][v] == 0) for v in range(num_n)])
        s.add([Implies(distance[p][v] == 0, And(node_partition[v] == p, root[p][v])) for v in range(num_n)])
        s.add([Implies(And(node_partition[v] == p, Not(root[p][v])), distance[p][v] > 0) for v in range(num_n)])
        
        #  - two nodes in the partition connected by an edge cannot have distance difference > 1
        for u, v in g.edges():
            # If both nodes are in the partition, their distances differ by at most 1
            s.add(Implies(And(node_partition[u] == p, node_partition[v] == p), 
                          Or(distance[p][v] == distance[p][u],
                             distance[p][v] == distance[p][u] + 1,
                             distance[p][v] == distance[p][u] - 1)))

        # A node with distance d must have at least one neighbor of distance d-1
        for v in range(num_n):
            # For non-root nodes in the partition
            s.add(Implies(And(node_partition[v] == p, Not(root[p][v])),
                    Or([And(Or(g.has_edge(v,u), g.has_edge(u,v)), 
                            node_partition[u] == p, 
                            distance[p][u] == distance[p][v] - 1) for u in range(num_n)])))

    reach = []

    if s.check() == sat:
        model = s.model()
        print(f"Satisfiable solution found with minimum total splits: {model[total_SIs]}")
        return print_solution(g, num_n, node_partition, count_PIs, count_SIs, root, distance, model)
    else:
        print("No satisfiable solution found")
        return {}

def try_partition(g: nx.DiGraph, max_qb: int, num_p: int) -> Dict[int, int]:
    s = Solver()

    # Extract some of the graph properties
    num_n = len(list(g.nodes))
    logger.info(f" Found {num_n} nodes")

    input_nodes: List[int] = []
    for n in g.nodes:
        if len(list(g.predecessors(n))) == 0:
            input_nodes.append(n)
    logger.info(f" {len(input_nodes)} inputs: {input_nodes}")

    output_nodes: List[int] = []
    for n in g.nodes:
        if len(list(g.successors(n))) == 0:
            output_nodes.append(n)
    logger.info(f" {len(output_nodes)} inputs: {output_nodes}")
    
    topo_sort = list(nx.topological_sort(g))

    # Define variables for each node's partition (0 or 1)
    node_partition = [Int(f'node_part{i}') for i in range(num_n)]

    # range of the partition values are 0..num_p-1
    for p in node_partition:
        s.add(p >= 0, p < num_p)

    # Define variables for each partition number of  primary inputs
    count_PIs = [Int(f'part_num_pis{i}') for i in range(num_p)]

    # we constraint the count to be [0, max_qb]
    for c in count_PIs:
        s.add(c >= 0, c <= max_qb)

    # Define variables for each partition number of meter inputs
    count_SIs = [Int(f'n_split{i}') for i in range(num_p)]

    # we constraint the count to be [0, max_qb]
    for c in count_SIs:
        s.add(c >= 0, c <= max_qb)

    # count the number of inputs of each partition
    # a. nodes with no predecessors (input nodes)
    for p in range(num_p):
        s.add(count_PIs[p] == Sum([If(node_partition[n] == p, 1, 0) for n in input_nodes]))

    # b. edges crossing partitions should be counted on the arrow side partition as inputs too
    for p in range(num_p):
        s.add(count_SIs[p] == Sum([If(And(node_partition[u] != node_partition[v], p == node_partition[v]),
                                       1, 0) for u,v,x in g.edges]))
  
    for p in range(num_p):
        s.add(count_PIs[p] + count_SIs[p] <= max_qb, count_PIs[p] + count_SIs[p] > 0)

    # Connectivity constraints: ensure that each partition is connected
    reach = [[Bool(f'reach_{i}_{j}') for j in range(num_n)] for i in range(num_n)]
    # NOTE: setting default killed the algo
    # for i in range(num_n):
    #    for j in range(num_n):
    #        s.add(reach[i][j] == False)
    
    if False:
        # node is a neighbor of itself
        for i in range(num_n):
            s.add(reach[i][i] == True)

        # node u accepts its predecessors v reach markings
        for i in range(num_n):
            u = topo_sort[i]
            for v in g.predecessors(u):
                logger.info(f"pred: {v} -> of: {u}")
                s.add(reach[v][u] == And(node_partition[u] == node_partition[v]))

                for w in nx.ancestors(g, u):
                    logger.info(f"    {w} -> {v}")
                    s.add(reach[w][u] == And(node_partition[u] == node_partition[v], node_partition[u] == node_partition[w], reach[w][v]))

        # now we require all partition outputs should be accssible from all partition inputs
        node_is_in = [Bool(f'node_is_in{i}') for i in range(num_n)]
        node_is_out = [Bool(f'node_is_out{i}') for i in range(num_n)]

        for i in range(num_n):
            preds = g.predecessors(i)
            logger.info(f"{i} predecessors: {list(preds)}")
            s.add(node_is_in[i] == Not(Or([node_partition[i] == node_partition[j] for j in preds])))
            succs = g.successors(i)
            logger.info(f"{i} successors: {list(succs)}")
            s.add(node_is_out[i] == Not(Or([node_partition[i] == node_partition[j] for j in succs])))

        for p in range(num_p):
            for i in range(num_n):
                for j in range(num_n):
                    if i != j:
                        s.add(Implies(And(node_is_in[i], node_is_out[j], node_partition[i] == p, node_partition[j] == p), reach[i][j]))

    if True:
        for i in input_nodes:
            for j in g.successors(i):
                s.add(node_partition[i] == node_partition[j])

        for i in output_nodes:
            for j in g.predecessors(i):
                s.add(node_partition[i] == node_partition[j])

        for i in range(num_n):
            for j in range(num_n):
                s.add(
                    reach[i][j] == Or(
                        # same node
                        i == j,
                        # neighbor of same partition
                        And(node_partition[i] == node_partition[j], g.has_edge(i, j)),
                        # exists node k that is connected to both - note this is recursive
                        Or([And(reach[i][k], reach[k][j], 
                                node_partition[i] == node_partition[k], 
                                node_partition[j] == node_partition[k], 
                                k != i, k != j, i != j) for k in range(num_n)])
                    )
                )

        for p in range(num_p):
            for i in range(num_n):
                for j in range(num_n):
                    if i != j:
                        s.add(Implies(And(node_partition[i] == p, node_partition[j] == p), reach[i][j]))

    # with open("constraints.log", "w") as cf:
    #    for constraint in s.assertions():
    #        print(constraint, file=cf)
    #    cf.close()

    if s.check() == sat:
        model = s.model()
        print("Satisfiable solution found:")
        return print_solution(g, num_n, node_partition, count_PIs, count_SIs, model)
    else:
        print("No satisfiable solution found")
        return {}

def main_function() -> None:
    parser = argparse.ArgumentParser(description='Quantum Circuits Partitioning')
    parser.add_argument(
        "-e", "--edges-csv-file", 
        dest="file_name", 
        required=True, 
        help="CSV file name containing edges: node1, node2, D|C."
    )

    parser.add_argument(
        "-q", "--qbs-max", 
        dest="max_qbs", 
        required=True, 
        help="Maximal number of QBits to try."
    )

    parser.add_argument(
        "-p", "--part-max", 
        dest="max_partitions", 
        default="5",
        help="Maximal number of Partitions try."
    )

    parser.add_argument(
        "-a", "--allow-part-with-no-in-out", 
        dest="no_in_out",
        action="store_true", 
        help="Dont require each partition to have at least 1 I that reach the O."
    )

    parser.add_argument(
        "-n", "--no-optimize", 
        dest="no_optimize",
        action="store_true", 
        help="Dont optimize minimum number of Splits, just SAT."
    )

    parser.add_argument(
        "-l",
        "--log",
        dest="log_level",
        default="INFO",
        help="log level ERROR/WARN/INFO/DEBUG.",
    )

    args = parser.parse_args()

    log_level_code = getattr(logging, args.log_level, None)
    if not isinstance(log_level_code, int):
        raise ValueError("Invalid log level: %s" % args.log_level)
    logging.basicConfig(level=log_level_code)

    max_qbs = args.max_qbs

    # build the orig graph
    g = load_graph(args.file_name)
    plot_graph(g, "Starting Graph")

    max_p = int(args.max_partitions) + 1
    for num_p in range(1, max_p):
        logger.info(f"Trying Max Qbits:{max_qbs} Max Partitions: {num_p}")
        if args.no_optimize:
            node_partition = try_partition(g, max_qbs, num_p)
        else:
            node_partition = opt_partition(g, max_qbs, num_p, args.no_in_out)

        if len(node_partition) > 0:
            plot_graph(g, "Partitioned Graph", node_partition=node_partition)
            break
        

if __name__ == "__main__":
    main_function()
