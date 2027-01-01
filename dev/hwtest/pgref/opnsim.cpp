// 書き込みの時刻表を OPN 系の模型に流し、WAV（チップ本来のレート、16 ビット、左右）にする。opnq.py の sim が呼ぶ。
//
//   opnsim <nuked|ymfm|fmgen|opnb>:<opn|opna|opn2|opn2c|opn2l> PLAN.txt OUT.wav SECONDS
//
// PLAN は「秒 番地(16 進) 値(16 進)」の行。PLAN の 0 秒は、WAV の 0.5 秒。クロックはどれも 8 MHz。
// nuked は、opn2 と opn2c が Nuked-OPN2（YM2612 と YM3438 の DAC）、opn と opna が Nuked-OPNB（YM2610B）。YM2203 の DAC の丸めは
// 持たないので、opn では、丸めの無い見本になる。YM2608 のリズムは、どの模型も鳴らさない（nuked と fmgen は持たず、ymfm は ROM が要る）。
// opn2l（YMF276）の模型は手元に無い。nuked と fmgen は YM3438 の 9 ビットの出力、ymfm はチャンネルごとに 14 ビットで頭打ちにする形、
// opnb（Nuked-OPNB）はチャンネルで区切らずに 16 ビットで頭打ちにする形の、見本として並べる。
// FM と SSG の大きさの比は、そろえていない。組み方は CMakeLists.txt。
#include <cstdio>
#include <deque>
#include <functional>
#include <memory>
#include <string>
#include <vector>
#include "simwav.h"
#include "ymfm_opn.h"
#include "opna.h"
#include "opna_ext.h"
extern "C" {
#include NUKED_OPN2_H
#include NUKED_OPNB_H
}

constexpr int CLOCK = 8000000;

struct Model
{
	std::function<void(int, int)> write;
	std::function<void(int *)> sample;
};

// 番地とデータを、4 標本に 1 組ずつ渡す
struct Queue
{
	std::deque<std::pair<int, int>> waiting;
	int phase = 0;
	template<class Bus> void step(Bus bus)
	{
		if (waiting.empty())
			return;
		int const part = waiting.front().first >> 8 & 1;
		if (phase == 0)
			bus(part * 2, waiting.front().first & 0xff);
		if (phase == 1)
			bus(part * 2 + 1, waiting.front().second);
		if (++phase == 4)
			phase = 0, waiting.pop_front();
	}
};

static Model nuked_opn2(bool ym3438)
{
	auto chip = std::make_shared<ym3438_t>();
	auto queue = std::make_shared<Queue>();
	OPN2_SetChipType(ym3438 ? ym3438_mode_readmode : ym3438_mode_ym2612);
	OPN2_Reset(chip.get());
	return {
		[queue](int a, int d) { queue->waiting.push_back({ a, d }); },
		[chip, queue](int *o) {
			queue->step([&](int port, int v) { OPN2_Write(chip.get(), port, uint8_t(v)); });
			o[0] = o[1] = 0;
			for (int i = 0; i < 24; i++)
			{
				Bit16s b[2];
				OPN2_Clock(chip.get(), b);
				o[0] += b[0], o[1] += b[1];
			}
		} };
}

static Model nuked_opnb(bool opn)
{
	auto chip = std::make_shared<opnb_t>();
	auto queue = std::make_shared<Queue>();
	auto alg = std::make_shared<std::vector<int>>(3);
	OPNB_Reset(chip.get(), opnb_type_ym2610b, nullptr, nullptr);
	while (chip->cycles)
	{
		int32_t b[3];
		OPNB_Clock(chip.get(), b);
	}
	return {
		[queue, alg, opn](int a, int d) {
			if (opn && a >= 0xb0 && a < 0xb3)
				(*alg)[a - 0xb0] = d & 7;
			// YM2610 の SSG と FM の番地は YM2608 と同じ。リズム（10h〜）は ADPCM-B になるので捨てる
			if (a < 0x10 || a >= 0x20)
				queue->waiting.push_back({ a, d });
		},
		[chip, queue, alg, opn](int *o) {
			queue->step([&](int port, int v) { OPNB_Write(chip.get(), port, uint8_t(v)); });
			double ssg = 0;
			int fm = 0;
			for (int i = 0; i < 24; i++)
			{
				int32_t b[3];
				OPNB_Clock(chip.get(), b);
				ssg += b[2];
				o[0] = b[0], o[1] = b[1];
				if (i != 4)
					continue;
				// スロットは S1・S3・S2・S4 の順
				static int const carriers[8] = { 8, 8, 8, 8, 12, 14, 14, 15 };
				for (int s = 0; s < 4; s++)
					for (int c = 0; c < 3; c++)
						if (carriers[(*alg)[c]] >> s & 1)
							fm += chip->fm_out[s * 6 + c];
			}
			if (opn)
				o[0] = o[1] = fm;
			o[0] += int(ssg / 24), o[1] += int(ssg / 24);
		} };
}

// タイマーを標本の刻みで進める。CSM は、あふれで鳴る
struct Host : ymfm::ymfm_interface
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

template<class Chip, bool Ssg> static Model ymfm_model(double rate)
{
	struct Body { Host host; Chip chip{ host }; };
	auto b = std::make_shared<Body>();
	b->chip.reset();
	// SSG のあるチップは、FM の標本より細かい刻みで出す
	int const times = int(b->chip.sample_rate(CLOCK) / rate + .5);
	return {
		[b](int a, int d) {
			int const hi = (a >> 8) * 2;
			b->chip.write(hi, uint8_t(a));
			b->chip.write(hi + 1, uint8_t(d));
		},
		[b, times](int *o) {
			double sum[2] = {};
			for (int k = 0; k < times; k++)
			{
				typename Chip::output_data x;
				b->chip.generate(&x, 1);
				b->host.run(double(CLOCK) / b->chip.sample_rate(CLOCK));
				double ssg = 0;
				if constexpr (Ssg)
					for (uint32_t i = Chip::OUTPUTS == 4 ? 1 : 2; i < Chip::OUTPUTS; i++)
						ssg += x.data[i] / 2;
				sum[0] += x.data[0] + ssg, sum[1] += x.data[Chip::OUTPUTS == 4 ? 0 : 1] + ssg;
			}
			o[0] = int(sum[0] / times), o[1] = int(sum[1] / times);
		} };
}

template<class Chip> static Model fmgen_model(double rate)
{
	auto chip = std::make_shared<Chip>();
	chip->Init(CLOCK, FM::Sample(rate));
	chip->SetTimerInMix(true);
	return {
		[chip](int a, int d) { chip->SetReg(a, d); },
		[chip](int *o) {
			FM::Sample b[2] = {};
			chip->Mix(b, 1);
			o[0] = b[0], o[1] = b[1];
		} };
}

int main(int argc, char **argv)
{
	if (argc < 5)
		return 2;
	std::string const name = argv[1];
	bool const opn = name.substr(name.find(':') + 1) == "opn";
	double const rate = CLOCK / (opn ? 72. : 144.);
	double gain = .5;
	Model m;
	if (name == "nuked:opn2") m = nuked_opn2(false), gain = 16;
	else if (name == "nuked:opn2c") m = nuked_opn2(true), gain = 16;
	else if (name == "nuked:opna") m = nuked_opnb(false);
	else if (name == "nuked:opn") m = nuked_opnb(true);
	else if (name == "ymfm:opn") m = ymfm_model<ymfm::ym2203, true>(rate);
	else if (name == "ymfm:opna") m = ymfm_model<ymfm::ym2608, true>(rate);
	else if (name == "ymfm:opn2") m = ymfm_model<ymfm::ym2612, false>(rate);
	else if (name == "ymfm:opn2c") m = ymfm_model<ymfm::ym3438, false>(rate);
	else if (name == "nuked:opn2l") m = nuked_opn2(true), gain = 7;      // 6 チャンネルを重ねる区間がある
	else if (name == "opnb:opn2l") m = nuked_opnb(false);
	else if (name == "ymfm:opn2l") m = ymfm_model<ymfm::ymf276, false>(rate);
	else if (name == "fmgen:opn2l") m = fmgen_model<FM::OPN2>(rate);
	else if (name == "fmgen:opn") m = fmgen_model<FM::OPN>(rate);
	else if (name == "fmgen:opna") m = fmgen_model<FM::OPNA>(rate), gain = .25;
	else if (name == "fmgen:opn2" || name == "fmgen:opn2c") m = fmgen_model<FM::OPN2>(rate);
	else
		return 2;
	return render(argv[2], argv[3], atof(argv[4]), rate, gain, m.write, m.sample);
}
