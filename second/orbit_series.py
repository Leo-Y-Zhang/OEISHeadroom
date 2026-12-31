"""A second program for A337114 and A347414: it counts every tree, exactly, with a power series.

    python second/orbit_series.py A337114 36        prints "n a(n)" for every n up to 36

Both sequences ask which partitions of n are the orbit sizes of a tree or a forest. The
programs in sequences/ build the set of these partitions, one kind of branch after the
other. This one never builds the set. It works out how many trees there are for every partition, and the answer
is the number of partitions for which that number is not zero.

Write a partition as a monomial, 3+1+1 as x1^2 x3. Let T and F be the sums of the monomials
of all rooted trees and of all rooted forests.

* A tree is a root and a forest: T = x1 F.
* A forest takes each rooted tree k = 0, 1, 2, ... times. The k copies can be exchanged, so
  every orbit grows by the factor k: F = product over the trees t of (1 + sum_k t[k]), where
  t[k] is the monomial of t with x_i replaced by x_ki. Taking the logarithm, the sum over all
  trees becomes one over all lists of factors K = (k1, ..., kr), because replacing x_i by
  x_k1i ... x_kri in T does it to every tree at once:
      log F = sum over K of (-1)^(r-1)/r T[K].
* Unrooted trees, with Otter's idea (1948): U = T - T^2/2 - T[1,1]/2 + T[2]. Every tree is
  wanted once, rooted at its centroid. A tree rooted anywhere else has one branch with more
  than half of the vertices. No other branch looks like it, so the orbits are those of this
  branch and those of the rest, and T^2/2 takes exactly these trees away.
  A tree with two centroids has two halves. If they differ, T has it twice and T^2/2 takes it
  away once. If they are equal, T^2/2 and T[1,1]/2 take it away, for its halves can be
  exchanged, and T[2] puts it back with every orbit twice as large.

The coefficients are whole numbers of any size, nothing is rounded or capped. U is a
difference of large numbers, so the program checks itself: a negative or a fractional
coefficient stops it, and so does a total over all partitions that is not the number of
rooted forests (A000081) or of trees (A000055) with n vertices.
"""
import sys
from collections import Counter
from math import factorial

MAX_N = 60
# A monomial is one whole number, its Heinz number: x_i is the i-th prime. Multiplying numbers
# multiplies monomials, and no two monomials share a number.
PRIME = [1] + [n for n in range(2, 300) if all(n % d for d in range(2, n))]


def variables(monomial):
    """The indices i of the x_i in a monomial, each as often as it occurs."""
    found, i = [], 1
    while monomial > 1:
        if monomial % PRIME[i]:
            i += 1
        else:
            monomial //= PRIME[i]
            found.append(i)
    return found


def substitute(series, factors):
    """series[K]: every x_i becomes the product of the x_ki, k in factors."""
    result = {}
    for monomial, coefficient in series.items():
        image = 1
        for i in variables(monomial):
            for k in factors:
                image *= PRIME[k * i]
        result[image] = result.get(image, 0) + coefficient
    return result


def add(total, series, times=1):
    for monomial, coefficient in series.items():
        total[monomial] = total.get(monomial, 0) + times * coefficient


def add_product(total, one, other):
    for a, c in one.items():
        for b, d in other.items():
            total[a * b] = total.get(a * b, 0) + c * d


def divide(series, by):
    """The series divided by a whole number, without the terms that are zero."""
    for monomial, coefficient in series.items():
        if coefficient < 0 or coefficient % by:
            raise ArithmeticError(f"{coefficient}/{by} trees with orbits {variables(monomial)}")
    return {monomial: coefficient // by for monomial, coefficient in series.items() if coefficient}


def factor_lists(total, largest):
    """The lists k1 >= k2 >= ... with the given sum, their order left out."""
    if total == 0:
        yield ()
    for k in range(min(total, largest), 0, -1):
        for rest in factor_lists(total - k, k):
            yield (k, *rest)


def rooted(limit):
    """F up to n = limit and T up to n = limit + 1, each a list of {monomial: how many}."""
    trees, forests = [{}, {PRIME[1]: 1}], [{1: 1}]
    slopes = [{}]  # slopes[n] = n times the part of log F with n vertices
    for n in range(1, limit + 1):
        slope = {}
        for size in range(1, n + 1):
            if n % size:
                continue
            for factors in factor_lists(n // size, n // size):
                r = len(factors)
                orders = factorial(r)
                for equal in Counter(factors).values():
                    orders //= factorial(equal)
                # n * orders / r is a whole number: n = size * sum(factors)
                times = (-1) ** (r - 1) * n * orders // r
                add(slope, substitute(trees[size], factors), times)
        slopes.append(slope)
        # F' = F (log F)', read off at degree n
        total = {}
        for k in range(1, n + 1):
            add_product(total, slopes[k], forests[n - k])
        forests.append(divide(total, n))
        trees.append({PRIME[1] * monomial: c for monomial, c in forests[n].items()})
    return trees, forests


def unrooted(trees, n):
    """U at n vertices, twice over to stay with whole numbers."""
    total = {}
    add(total, trees[n], 2)
    square = {}
    for size in range(1, n):
        add_product(square, trees[size], trees[n - size])
    add(total, square, -1)
    if n % 2 == 0:
        add(total, substitute(trees[n // 2], (1, 1)), -1)
        add(total, substitute(trees[n // 2], (2,)), 2)
    return divide(total, 2)


def totals(limit):
    """The numbers of rooted and of unrooted trees with n = 0..limit vertices, orbits left out.

    These are the recurrences of Cayley and of Otter, known for a long time. They say nothing
    about the orbits, so that they can judge the sums over all of them.
    """
    r = [0, 1]
    for n in range(1, limit):
        r.append(sum(sum(d * r[d] for d in range(1, k + 1) if k % d == 0) * r[n + 1 - k]
                     for k in range(1, n + 1)) // n)
    t = [1] + [r[n] - (sum(r[i] * r[n - i] for i in range(1, n)) - (r[n // 2] if n % 2 == 0 else 0))
               // 2 for n in range(1, limit + 1)]
    return r, t


def terms(sequence, limit):
    """n -> a(n) for n = 1..limit."""
    all_rooted, all_unrooted = totals(limit + 1)
    if sequence == "A347414":
        _, series = rooted(limit)
        expected = all_rooted[1:]  # a forest and a root are a tree
    else:
        trees, _ = rooted(limit - 1)
        series = [{}] + [unrooted(trees, n) for n in range(1, limit + 1)]
        expected = all_unrooted
    for n in range(1, limit + 1):
        if sum(series[n].values()) != expected[n]:
            raise ArithmeticError(f"{sum(series[n].values())} trees or forests with {n} "
                                  f"vertices, there are {expected[n]}")
    return {n: len(series[n]) for n in range(1, limit + 1)}


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("A337114", "A347414") \
            or not sys.argv[2].isdigit() or not 1 <= int(sys.argv[2]) <= MAX_N:
        sys.exit(f"usage: orbit_series.py A337114|A347414 LAST_N, with LAST_N from 1 to {MAX_N}")
    for index, value in terms(sys.argv[1], int(sys.argv[2])).items():
        print(index, value)
