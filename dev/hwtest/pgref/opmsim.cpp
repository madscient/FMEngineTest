// 書き込みの時刻表を OPM 系の模型に流し、WAV（チップ本来のレート、16 ビット、左右）にする。opmq.py の sim が呼ぶ。
//
//   opmsim <nuked|ymfm|fmgen|lle>:<opm|opp|opz> PLAN.txt OUT.wav SECONDS
//
// PLAN は「秒 番地(16 進) 値(16 進)」の行。PLAN の 0 秒は、WAV の 0.5 秒。nuked は opm と opp、lle は opz だけ。
// 組み方は CMakeLists.txt。
#include <cstdio>
#include <deque>
#include <functional>
#include <memory>
#include <string>
#include <vector>
#include "opzlle.h"
#include "simwav.h"
#include "ymfm_opm.h"
#include "ymfm_opz.h"
#include "opm.h"
#include "opp.h"
#include "opz.h"
extern "C" {
#include NUKED_OPM_H
}

constexpr int CLOCK = 3579545;

struct Model
{
	std::function<void(int, int)> write;
	std::function<void(int *)> sample;
};

// 番地とデータを、チップが受け取れる間隔で順に渡す
struct Queue
{
	std::deque<std::pair<int, int>> waiting;
};

static Model nuked(bool opp)
{
	auto chip = std::make_shared<opm_t>();
	auto queue = std::make_shared<Queue>();
	auto phase = std::make_shared<int>(0);
	OPM_Reset(chip.get(), opp ? opm_flags_ym2164 : opm_flags_none);
	return {
		[queue](int a, int d) { queue->waiting.push_back({ a, d }); },
		[chip, queue, phase](int *o) {
			auto &q = queue->waiting;
			if (!q.empty())
			{
				if (*phase == 0) OPM_Write(chip.get(), 0, uint8_t(q.front().first));
				if (*phase == 1) OPM_Write(chip.get(), 1, uint8_t(q.front().second));
				if (++*phase == 3)
					*phase = 0, q.pop_front();
			}
			int32_t x[2];
			uint8_t a, b;
			for (int i = 0; i < 32; i++)
				OPM_Clock(chip.get(), x, &a, &b, nullptr);
			o[0] = x[0], o[1] = x[1];
		} };
}

static Model lle()
{
	auto chip = std::make_shared<OpzLle>();
	auto queue = std::make_shared<Queue>();
	auto busy = std::make_shared<int>(0);
	return {
		[queue](int a, int d) {
			// 模型は 08h の bit4 と bit5 が実チップと入れ替わっていて、TL の bit7（少しずつ動かす機能）の止まり方も違う
			if (a == 0x08)
				d = (d & 0xcf) | (d & 0x10) << 1 | (d & 0x20) >> 1;
			if ((a & 0xe0) == 0x60)
				d &= 0x7f;
			queue->waiting.push_back({ a, d });
		},
		[chip, queue, busy](int *o) {
			auto &q = queue->waiting;
			if (!q.empty() && !*busy)
			{
				chip->bus(0, q.front().first);
				chip->bus(1, q.front().second);
				chip->clocks(16);
				q.pop_front();
				*busy = 3;
			}
			else
			{
				chip->clocks(64);
				if (*busy)
					--*busy;
			}
			o[0] = chip->left, o[1] = chip->right;
		} };
}

template<class Chip> static Model ymfm_model()
{
	struct Host { ymfm::ymfm_interface intf; Chip chip{ intf }; };
	auto h = std::make_shared<Host>();
	h->chip.reset();
	return {
		[h](int a, int d) { h->chip.write_address(uint8_t(a)); h->chip.write_data(uint8_t(d)); },
		[h](int *o) {
			typename Chip::output_data x;
			h->chip.generate(&x, 1);
			o[0] = x.data[0], o[1] = x.data[1];
		} };
}

template<class Chip> static Model fmgen_model()
{
	auto chip = std::make_shared<Chip>();
	chip->Init(CLOCK, CLOCK / 64);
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
	Model m;
	if (name == "nuked:opm") m = nuked(false);
	else if (name == "nuked:opp") m = nuked(true);
	else if (name == "lle:opz") m = lle();
	else if (name == "ymfm:opm") m = ymfm_model<ymfm::ym2151>();
	else if (name == "ymfm:opp") m = ymfm_model<ymfm::ym2164>();
	else if (name == "ymfm:opz") m = ymfm_model<ymfm::ym2414>();
	else if (name == "fmgen:opm") m = fmgen_model<FM::OPM>();
	else if (name == "fmgen:opp") m = fmgen_model<FM::OPP>();
	else if (name == "fmgen:opz") m = fmgen_model<FM::OPZ>();
	else
		return 2;
	return render(argv[2], argv[3], atof(argv[4]), CLOCK / 64., 1, m.write, m.sample);
}
