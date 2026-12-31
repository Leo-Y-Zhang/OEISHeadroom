/* A second program for five of the seven sequences: it lists the objects one at a time.
 *
 *   cc -O2 -o plain_count second/plain_count.c
 *   ./plain_count A353403 27        prints "n a(n)" for every n up to 27
 *
 * The programs in sequences/ are fast because they never look at most of the objects they
 * count: they merge states, use symmetries and pack numbers. This one does none of that. It
 * builds each object from the definition and adds one. It was written from the definitions
 * in the OEIS and shares no code, no language and no shortcut with the others. Where it
 * cuts a search short, it does so only because the part already built breaks the definition.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MAX_N 63
typedef unsigned long long u64;

static u64 tally[MAX_N + 1];
static int limit;
static int part[MAX_N + 1];

static void die(const char *why) {
    fprintf(stderr, "plain_count: %s\n", why);
    exit(2);
}

/* ---- A353403: compositions of n whose own reversed run-lengths are a subsequence ---- */

static void run_length_compositions(void) {
    tally[0] = 1; /* the empty composition */
    for (int n = 1; n <= limit; n++) {
        /* bit i of cuts set: a part ends after the unit i + 1 */
        for (u64 cuts = 0; cuts < 1ULL << (n - 1); cuts++) {
            int parts = 0, size = 1, run[MAX_N + 1], runs = 0;
            for (int i = 0; i < n - 1; i++) {
                if (cuts >> i & 1) {
                    part[parts++] = size;
                    size = 1;
                } else {
                    size++;
                }
            }
            part[parts++] = size;
            for (int i = 0; i < parts; i++) {
                if (i && part[i] == part[i - 1]) run[runs - 1]++;
                else run[runs++] = 1;
            }
            int wanted = runs - 1;
            for (int i = 0; i < parts && wanted >= 0; i++) {
                if (part[i] == run[wanted]) wanted--;
            }
            if (wanted < 0) tally[n]++;
        }
    }
}

/* ---- A325555 and A325556: necklace compositions with distinct differences up to sign ---- */

static int first_among_its_rotations(int parts) {
    for (int turn = 1; turn < parts; turn++) {
        for (int i = 0; i < parts; i++) {
            int other = part[(i + turn) % parts];
            if (other < part[i]) return 0;
            if (other > part[i]) break;
        }
    }
    return 1;
}

static void extend_necklace(int parts, int sum, u64 differences, int circular) {
    int closing = abs(part[0] - part[parts - 1]);
    if (!(circular && differences >> closing & 1) && first_among_its_rotations(parts)) tally[sum]++;
    /* a part below the first one would make another rotation come first */
    for (int next = part[0]; sum + next <= limit; next++) {
        u64 difference = 1ULL << abs(next - part[parts - 1]);
        if (differences & difference) continue;
        part[parts] = next;
        extend_necklace(parts + 1, sum + next, differences | difference, circular);
    }
}

static void necklaces(int circular) {
    for (part[0] = 1; part[0] <= limit; part[0]++) extend_necklace(1, part[0], 0, circular);
}

/* ---- A323586: plane partitions of n with no repeated rows ---- */

static int row[MAX_N + 1][MAX_N + 2]; /* row[0] is a wall of large numbers, each row ends with 0 */

static void extend_plane_partition(int r, int column, int sum, int smaller) {
    /* row r has its first `column` entries; `smaller`: one of them is below the entry above it */
    int above = row[r - 1][column];
    if (column > 0 && (smaller || above > 0)) { /* the row may end here, and differs from the last */
        row[r][column] = 0;
        tally[sum]++;
        extend_plane_partition(r + 1, 0, sum, 0);
    }
    int most = column && row[r][column - 1] < above ? row[r][column - 1] : above;
    if (most > limit - sum) most = limit - sum;
    for (int entry = 1; entry <= most; entry++) {
        row[r][column] = entry;
        extend_plane_partition(r, column + 1, sum + entry, smaller || entry < above);
    }
}

static void plane_partitions(void) {
    for (int i = 0; i <= MAX_N + 1; i++) row[0][i] = MAX_N + 1;
    tally[0] = 1; /* the empty plane partition */
    extend_plane_partition(1, 0, 0, 0);
}

/* ---- A319381: plane trees in which each branch is a direct branch of the one before it ---- */

struct tree { int size, first, branches; }; /* its branches are pool[first .. first + branches - 1] */
static struct tree *trees;
static int *pool, tree_count, tree_room, pool_count, pool_room;

static void keep_tree(int size, const int *branch, int branches) {
    if (tree_count == tree_room) {
        tree_room = tree_room ? 2 * tree_room : 1024;
        trees = realloc(trees, tree_room * sizeof *trees);
    }
    while (pool_count + branches > pool_room) {
        pool_room = pool_room ? 2 * pool_room : 1024;
        pool = realloc(pool, pool_room * sizeof *pool);
    }
    if (!trees || (!pool && branches)) die("out of memory");
    trees[tree_count++] = (struct tree){size, pool_count, branches};
    for (int i = 0; i < branches; i++) pool[pool_count++] = branch[i];
}

/* All trees of exactly `size` nodes whose branches begin with the given ones. */
static void extend_tree(int size, int used, int *branch, int branches) {
    if (used == size) {
        tally[size]++;
        if (size < limit) keep_tree(size, branch, branches);
        return;
    }
    int last = branch[branches - 1], before = 0;
    for (int i = 0; i < trees[last].branches; i++) {
        int next = pool[trees[last].first + i];
        /* two equal branches would give the same tree twice; sizes fall, so there are none */
        if (i && trees[next].size >= before) die("two branches of one tree have the same size");
        before = trees[next].size;
        if (used + before > size) continue;
        branch[branches] = next;
        extend_tree(size, used + before, branch, branches + 1);
    }
}

static void plane_trees(void) {
    int branch[MAX_N + 1];
    tally[1] = 1;
    keep_tree(1, branch, 0);
    for (int size = 2; size <= limit; size++) {
        int smaller = tree_count; /* every tree with fewer nodes */
        for (branch[0] = 0; branch[0] < smaller; branch[0]++) {
            extend_tree(size, 1 + trees[branch[0]].size, branch, 1);
        }
    }
}

int main(int argc, char **argv) {
    if (argc != 3 || (limit = atoi(argv[2])) < 1 || limit > MAX_N) {
        die("usage: plain_count SEQUENCE LAST_N, with LAST_N from 1 to 63");
    }
    int first = 1;
    if (!strcmp(argv[1], "A353403")) first = 0, run_length_compositions();
    else if (!strcmp(argv[1], "A323586")) first = 0, plane_partitions();
    else if (!strcmp(argv[1], "A325555")) necklaces(0);
    else if (!strcmp(argv[1], "A325556")) necklaces(1);
    else if (!strcmp(argv[1], "A319381")) plane_trees();
    else die("the sequences are A319381, A323586, A325555, A325556 and A353403");
    for (int n = first; n <= limit; n++) printf("%d %llu\n", n, tally[n]);
    return 0;
}
