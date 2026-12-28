/* Nuked-OPLL か emu2413 に、時刻表どおりの書き込みを流して、48kHz モノラルの float を書く。引数は ymfmsim.cpp と同じで、
 * opll2.py・pgstop.py の model に、ymfmsim.exe の代わりに渡せる。
 *   opllsim opll|opll2 PLAN.txt OUT.f32      PLAN は「秒 番地(16 進) 値(16 進)」の行
 *
 * Nuked-OPLL は GPL-2.0、emu2413 は MIT。どちらのソースもこのリポジトリに入れない。隣の NukedEngine と DSAemuEngine の
 * サブモジュールを使う。emu2413 は、YM2420 を持つ 1.7.1 以降。
 * 組み方（dev/hwtest で、MSVC の x64 のツール プロンプトから。1 つずつ別の exe になる）：
 *   set N=..\..\..\NukedEngine\cores\opll
 *   cl /utf-8 /O2 /I%N% /Fo<DIR>\ /Fe<DIR>\nukedsim.exe pgref\opllsim.c %N%\opll.c
 *   set E=..\..\..\DSAemuEngine\extern\emu2413
 *   cl /utf-8 /O2 /DUSE_EMU2413 /I%E% /Fo<DIR>\ /Fe<DIR>\emusim.exe pgref\opllsim.c %E%\emu2413.c
 */
#define _CRT_SECURE_NO_WARNINGS
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#ifdef USE_EMU2413
#include "emu2413.h"
static OPLL *chip;

static void start(int opll2)
{
	chip = OPLL_new(3579545, 49716);
	OPLL_setChipType(chip, opll2 ? OPLL_YM2420 : OPLL_YM2413);
	OPLL_reset(chip);
}

/* 1 標本。書き込みがあれば、その標本の頭で効く */
static double sample(int write, unsigned a, unsigned d)
{
	if (write)
		OPLL_writeReg(chip, a, (uint8_t)d);
	return OPLL_calc(chip) / 32768.0;
}
#else
#include "opll.h"
static opll_t chip;

static void start(int opll2)
{
	int32_t o[2];
	OPLL_Reset(&chip, opll2 ? opll_type_ym2420 : opll_type_ym2413);
	for (int i = 0; i < 1800; i++)
		OPLL_Clock(&chip, o);
}

/* 1 標本は 18 クロック。番地とデータを分けて書き、データは次の標本のうちに取り込まれる */
static double sample(int write, unsigned a, unsigned d)
{
	int32_t o[2];
	double sum = 0;
	for (int i = 0; i < 18; i++)
	{
		if (write && i == 0)
			OPLL_Write(&chip, 0, (uint8_t)a);
		if (write && i == 6)
			OPLL_Write(&chip, 1, (uint8_t)d);
		OPLL_Clock(&chip, o);
		sum += o[0] + o[1];
	}
	return sum / 4096;
}
#endif

int main(int argc, char **argv)
{
	static struct { double t; unsigned a, d; } e[65536];
	double const fs = 3579545 / 72.0;
	double prev = 0, next = 0;
	int n = 0, k = 0;
	long i = 0;
	FILE *f;

	if (argc != 4 || (strcmp(argv[1], "opll") && strcmp(argv[1], "opll2")))
		return 2;
	f = fopen(argv[2], "r");
	while (n < 65536 && fscanf(f, "%lf %x %x", &e[n].t, &e[n].a, &e[n].d) == 3)
		n++;
	fclose(f);
	start(!strcmp(argv[1], "opll2"));
	f = fopen(argv[3], "wb");
	for (double t = 0; t < e[n - 1].t + 1.5; t = ++i / fs)
	{
		/* 書き込みどうしは 3 標本あける（データの後の待ちは 84 クロック） */
		static long free_at = 0;
		int w = k < n && e[k].t + 0.5 <= t && i >= free_at;
		double cur = sample(w, w ? e[k].a : 0, w ? e[k].d : 0);
		if (w)
			k++, free_at = i + 3;
		for (; next <= t; next += 1.0 / 48000)
		{
			float v = (float)(cur + (prev - cur) * (t - next) * fs);
			fwrite(&v, 4, 1, f);
		}
		prev = cur;
	}
	fclose(f);
	return 0;
}
