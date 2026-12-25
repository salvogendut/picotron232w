/* SPDX-License-Identifier: GPL-3.0-or-later */
#ifndef C128_CHECK_H
#define C128_CHECK_H
#include <stdio.h>
#include <stdlib.h>
static int checks;
#define CHECK(c) do { ++checks; if (!(c)) { fprintf(stderr, "%s:%d: CHECK failed: %s\n", __FILE__, __LINE__, #c); exit(1); } } while (0)
#define CHECK_EQ(a, b) do { long long _a = (long long)(a), _b = (long long)(b); ++checks; \
    if (_a != _b) { fprintf(stderr, "%s:%d: %s == %lld, expected %lld\n", __FILE__, __LINE__, #a, _a, _b); exit(1); } } while (0)
#endif
