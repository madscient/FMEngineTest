// ymfm に、時刻表どおりの書き込みを流して、48kHz モノラルの float を書く。pgstop.py・dt2key.py・csmkey.py の model が呼ぶ。
//
//   ymfmsim CHIP PLAN.txt OUT.f32      PLAN は「秒 番地(16 進) 値(16 進)」の行
//
// ymfm（BSD-3-Clause）はこのリポジトリに入れない。ymfm-fix か上流の ymfm を隣に置いて組む。dev/hwtest で、MSVC の x64 の
// ツール プロンプトから（Y は ymfm の src）：
//   set Y=..\..\..\ymfm-fix\src
//   cl /utf-8 /O2 /DNDEBUG /EHsc /std:c++14 /Fo<DIR>\ /Fe<DIR>\ymfmsim.exe /I%Y% pgref\ymfmsim.cpp %Y%\ymfm_opn.cpp %Y%\ymfm_opl.cpp %Y%\ymfm_opm.cpp %Y%\ymfm_opz.cpp %Y%\ymfm_adpcm.cpp %Y%\ymfm_pcm.cpp %Y%\ymfm_ssg.cpp
// YM2420 は ymfm-fix にだけある。上流の ymfm で組むときは /DNO_YM2420 を足す（opll2 が使えなくなる）
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#include "ymfm_opn.h"
#include "ymfm_opl.h"
#include "ymfm_opm.h"
#include "ymfm_opz.h"

struct ev { double t; unsigned a, d; };

// タイマーを標本の刻みで進める。CSM は、あふれで鳴る
struct host : ymfm::ymfm_interface
{
	double left[2] = { -1, -1 };
	void ymfm_set_timer(uint32_t n, int32_t clocks) override { left[n] = clocks; }
	void run(double clocks)
	{
		for (uint32_t n = 0; n < 2; n++)
		{
			if (left[n] < 0 || (left[n] -= clocks) > 0)
				continue;
			double const over = left[n];
			left[n] = -1;
			m_engine->engine_timer_expired(n);
			if (left[n] >= 0)
				left[n] += over;
		}
	}
};

template<class Chip>
static int play(std::vector<ev> const &e, uint32_t clock, double gain, char const *out)
{
	host intf;
	Chip chip(intf);
	chip.reset();
	double const fs = chip.sample_rate(clock);
	FILE *f = fopen(out, "wb");
	typename Chip::output_data o;
	double prev = 0, cur = 0, next = 0;
	int const right = Chip::OUTPUTS == 2 || Chip::OUTPUTS == 6 ? 1 : 0;
	size_t k = 0;
	long n = 0;
	for (double t = 0; t < e.back().t + 1.5; t = ++n / fs)
	{
		for (; k < e.size() && e[k].t + 0.5 <= t; k++)
		{
			unsigned hi = (e[k].a >> 8) * 2;
			chip.write(hi, uint8_t(e[k].a));
			chip.write(hi + 1, uint8_t(e[k].d));
		}
		intf.run(clock / fs);
		chip.generate(&o, 1);
		cur = 0;
		for (int i = 0; i < int(Chip::OUTPUTS) && i <= (right ? 5 : 0); i++)
			cur += o.data[i] * gain;
		for (; next <= t; next += 1.0 / 48000)
		{
			float v = float(cur + (prev - cur) * (t - next) * fs);
			fwrite(&v, 4, 1, f);
		}
		prev = cur;
	}
	fclose(f);
	return 0;
}

int main(int argc, char **argv)
{
	if (argc != 4)
		return 2;
	std::vector<ev> e;
	FILE *f = fopen(argv[2], "r");
	ev x;
	while (fscanf(f, "%lf %x %x", &x.t, &x.a, &x.d) == 3)
		e.push_back(x);
	fclose(f);
	if (!strcmp(argv[1], "opna"))
		return play<ymfm::ym2608>(e, 8000000, 1.0 / 65536, argv[3]);
	if (!strcmp(argv[1], "y8950"))
		return play<ymfm::y8950>(e, 3579545, 1.0 / 65536, argv[3]);
	if (!strcmp(argv[1], "opl2"))
		return play<ymfm::ym3812>(e, 3579545, 1.0 / 65536, argv[3]);
	if (!strcmp(argv[1], "opl"))
		return play<ymfm::ym3526>(e, 3579545, 1.0 / 65536, argv[3]);
	if (!strcmp(argv[1], "opl3"))
		return play<ymfm::ymf262>(e, 14318180, 1.0 / 65536, argv[3]);
	if (!strcmp(argv[1], "opl4"))
		return play<ymfm::ymf278b>(e, 33868800, 1.0 / 65536, argv[3]);
	if (!strcmp(argv[1], "opm"))
		return play<ymfm::ym2151>(e, 3579545, 1.0 / 131072, argv[3]);
	if (!strcmp(argv[1], "opp"))
		return play<ymfm::ym2164>(e, 3579545, 1.0 / 131072, argv[3]);
	if (!strcmp(argv[1], "opz"))
		return play<ymfm::ym2414>(e, 3579545, 1.0 / 131072, argv[3]);
#ifndef NO_YM2420
	if (!strcmp(argv[1], "opll2"))
		return play<ymfm::ym2420>(e, 3579545, 1.0 / 65536, argv[3]);
#endif
	if (strcmp(argv[1], "opll"))
		return 2;
	return play<ymfm::ym2413>(e, 3579545, 1.0 / 65536, argv[3]);
}
