/* J604 laboratory comparator for *completed* Linux A120 results only.
 * No I/O, allocation, request generation, callbacks or kernel dependencies.
 * Caller owns a zero-initialized, non-stack object and serializes both passes.
 * All data and identities stay private. Report counts only after two finishes.
 * Input contract: a matching inner-panel invocation; verify method, task,
 * block index and power-cycle provenance separately in the source adapter.
 */
#ifndef J604_LUS_MEMORY_H
#define J604_LUS_MEMORY_H

struct j604_lus_group {
    unsigned char header[74];
    unsigned char rows[130][38];
    unsigned char seen[130];
    unsigned char configured;
    unsigned char different;
};

struct j604_lus_memory {
    struct j604_lus_group group[2];
    unsigned char phase;
    unsigned char failed;
};

static inline unsigned long long j604_lus_value(const unsigned char *p, unsigned len)
{
    unsigned long long v = 0;
    while (len)
        v = (v << 8) | p[--len];
    return v;
}

static inline int j604_lus_fail(struct j604_lus_memory *state)
{
    state->failed = 1;
    return -1;
}

static inline int j604_lus_axis(const unsigned char *p, unsigned width,
                                unsigned count, unsigned long long key)
{
    unsigned i;
    for (i = 0; i < count; ++i)
        if (j604_lus_value(p + width*i, width) == key)
            return (int)i;
    return -1;
}

static inline int j604_lus_increasing(const unsigned char *p, unsigned width,
                                      unsigned count)
{
    unsigned i;
    for (i = 1; i < count; ++i)
        if (j604_lus_value(p + width*(i-1), width) >=
            j604_lus_value(p + width*i, width))
            return 0;
    return 1;
}

/* The returned data follow the request only as two separate arguments.
 * Never call this on an outstanding transaction or its asynchronous reply.
 */
static inline int j604_lus_accept(struct j604_lus_memory *state,
                                  unsigned pass, int ret,
                                  const unsigned char *req, unsigned in_len,
                                  const unsigned char *out, unsigned out_len)
{
    struct j604_lus_group *g;
    unsigned long long group, width;
    unsigned block, count, i, slot;
    int x, y, z;

    if (!state || state->failed)
        return -1;
    if (pass > 1 || state->phase != pass || ret ||
        !req || !out || in_len != 92 || out_len != 4100)
        return j604_lus_fail(state);
    if (j604_lus_value(out+4096, 4))
        return j604_lus_fail(state);
    block = (unsigned)j604_lus_value(req+8, 4);
    count = (unsigned)j604_lus_value(req+80, 4);
    width = j604_lus_value(req+84, 8);
    if (!((block == 55 && count == 1 && width == 76) ||
          (block == 54 && count == 4 && width == 68)))
        return j604_lus_fail(state);
    group = j604_lus_value(req+16+8*(count-1), 8);
    if ((group != 0 && group != 2) || j604_lus_value(out, 4) != 1)
        return j604_lus_fail(state);
    g = &state->group[group/2];
    if (block == 55) {
        if (g->configured ||
            j604_lus_value(out+66, 2) != 10 ||
            j604_lus_value(out+68, 2) != 9 ||
            j604_lus_value(out+70, 2) != 2 ||
            j604_lus_value(out+72, 2) != 4 ||
            !j604_lus_increasing(out+4, 4, 10) ||
            !j604_lus_increasing(out+44, 2, 9) ||
            !j604_lus_increasing(out+64, 1, 2))
            return j604_lus_fail(state);
        for (i = 0; i < sizeof(g->header); ++i) {
            if (!pass)
                g->header[i] = out[i];
            else if (g->header[i] != out[i])
                return j604_lus_fail(state);
        }
        g->configured = 1;
        return 0;
    }
    if (!g->configured || j604_lus_value(out+4, 4) != 10)
        return j604_lus_fail(state);
    z = j604_lus_axis(g->header+64, 1, 2, j604_lus_value(req+32, 8));
    x = j604_lus_axis(g->header+44, 2, z == 0 ? 9 : 4, j604_lus_value(req+16, 8));
    y = j604_lus_axis(g->header+4, 4, 10, j604_lus_value(req+24, 8));
    if (x < 0 || y < 0 || z < 0)
        return j604_lus_fail(state);
    slot = (z ? 90u : 0u) + 10u*(unsigned)x + (unsigned)y;
    if (slot >= 130 || g->seen[slot])
        return j604_lus_fail(state);
    g->seen[slot] = 1;
    for (i = 0; i < sizeof(g->rows[slot]); ++i) {
        if (!pass)
            g->rows[slot][i] = out[i];
        else if (out[i] != g->rows[slot][i]) {
            ++g->different;
            break;
        }
    }
    return 0;
}

static inline int j604_lus_finish(struct j604_lus_memory *state, unsigned pass)
{
    unsigned g, i;
    if (!state || state->failed)
        return -1;
    if (pass > 1 || state->phase != pass)
        return j604_lus_fail(state);
    for (g = 0; g < 2; ++g) {
        if (!state->group[g].configured)
            return j604_lus_fail(state);
        state->group[g].configured = 0;
        for (i = 0; i < 130; ++i) {
            if (!state->group[g].seen[i])
                return j604_lus_fail(state);
            state->group[g].seen[i] = 0;
        }
    }
    ++state->phase;
    return 0;
}

static inline int j604_lus_differences(const struct j604_lus_memory *state,
                                       unsigned group)
{
    if (!state || state->failed || state->phase != 2 || (group != 0 && group != 2))
        return -1;
    return state->group[group/2].different;
}
#endif
