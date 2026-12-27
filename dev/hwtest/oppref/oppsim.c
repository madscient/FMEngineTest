/* Nuked-OPM か YM2151-LLE に、書き込みの列を通して波形を書き出す。opptest.py の model と fine が呼ぶ。
 *   oppsim <nuked|lle> <opp|opm> script.txt out.raw
 * script.txt は 1 行に 1 つで、"w RR VV"（レジスタと値。16 進）か "s N"（N 標本鳴らす）。書き込みは 1 件 3 標本。
 * out.raw は標本（64 クロック）ごとに int32 の L、R。
 * Nuked-OPM は LGPL-2.1、YM2151-LLE（https://github.com/nukeykt/YM2151-LLE ）は GPL-2.0。どちらのソースもこのリポジトリに
 * 入れない。Nuked-OPM は隣の NukedEngine のサブモジュール（cores/opm）、YM2151-LLE は隣に clone したものを使う。
 * 組み方（vcvars64 の環境で、このディレクトリから。<DIR> は作業用のディレクトリ）：
 *   cl /O2 /utf-8 /I ..\..\..\..\NukedEngine\cores\opm /I ..\..\..\..\YM2151-LLE oppsim.c
 *      ..\..\..\..\NukedEngine\cores\opm\opm.c ..\..\..\..\YM2151-LLE\fmopm.c /Fo<DIR>\ /Fe<DIR>\oppsim.exe
 * YM2151-LLE の描画は、実時間の数倍かかる。 */
#include <stdio.h>
#include <string.h>
#include <stdint.h>
#include "opm.h"
#include "fmopm.h"

static opm_t nuked;
static fmopm_t lle;
static int use_lle;
static FILE *out;
static int32_t left, right;
static uint32_t so_bits;
static int prev_sh1, prev_sh2;

/* YM3012 に渡る 13 ビット（仮数 10、指数 3）を、直線の値に戻す */
static int32_t dac(uint32_t bits)
{
    int e = (bits >> 10) & 7, m = (int)(bits & 1023) - 512;
    return (m << e) >> 1;
}

static void lle_clock(void)
{
    FMOPM_Clock(&lle, 0);
    FMOPM_Clock(&lle, 1);
}

/* マスタークロック 2 つ分 */
static void step(void)
{
    if (!use_lle) {
        int32_t o[2];
        uint8_t sh1, sh2, so;
        OPM_Clock(&nuked, o, &sh1, &sh2, &so);
        left = o[0];
        right = o[1];
        return;
    }
    for (int k = 0; k < 2; k++) {
        lle_clock();
        if (!lle.clk2)
            continue;
        if (prev_sh2 && !lle.o_sh2)
            left = dac(so_bits);
        if (prev_sh1 && !lle.o_sh1)
            right = dac(so_bits);
        prev_sh1 = lle.o_sh1;
        so_bits = (so_bits >> 1) | ((uint32_t)(lle.o_so & 1) << 12);
        prev_sh2 = lle.o_sh2;
    }
}

static void put(void)
{
    fwrite(&left, 4, 1, out);
    fwrite(&right, 4, 1, out);
}

static void sample(unsigned n)
{
    while (n--) {
        for (int i = 0; i < 32; i++)
            step();
        put();
    }
}

static void bus(int a0, int v, int samples)
{
    if (!use_lle) {
        nuked.write_data = v;
        if (a0)
            nuked.write_d = 1;
        else
            nuked.write_a = 1;
        sample(samples);
        return;
    }
    lle.input.a0 = a0;
    lle.input.data = v;
    lle.input.cs = lle.input.wr = 0;
    for (int i = 0; i < 4; i++)
        lle_clock();
    lle.input.cs = lle.input.wr = 1;
    for (int i = 0; i < 60; i++)
        lle_clock();
    put();
    sample(samples - 1);
}

int main(int argc, char **argv)
{
    if (argc != 5) {
        fprintf(stderr, "usage: oppsim <nuked|lle> <opp|opm> script.txt out.raw\n");
        return 1;
    }
    use_lle = !strcmp(argv[1], "lle");
    int opp = !strcmp(argv[2], "opp");
    FILE *f = fopen(argv[3], "r");
    out = fopen(argv[4], "wb");
    if (!f || !out)
        return 2;
    if (!use_lle) {
        OPM_Reset(&nuked, opp ? opm_flags_ym2164 : opm_flags_none);
    } else {
        lle.input.ym2164 = opp;
        lle.input.cs = lle.input.wr = lle.input.rd = 1;
        lle.input.ic = 0;
        for (int i = 0; i < 64 * 256; i++)
            lle_clock();
        lle.input.ic = 1;
        for (int i = 0; i < 64 * 4; i++)
            lle_clock();
    }
    char line[256];
    while (fgets(line, sizeof line, f)) {
        unsigned a, b;
        if (sscanf(line, "w %x %x", &a, &b) == 2) {
            bus(0, a, 1);
            bus(1, b, 2);
        } else if (sscanf(line, "s %u", &a) == 1) {
            sample(a);
        }
    }
    fclose(out);
    return 0;
}
