// opmsim と opnsim の共通部分。時刻表を読み、模型を 1 標本ずつ進めて WAV に書く
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <functional>
#include <vector>

struct Event { double t; unsigned a, d; };

// gain は、16 ビットに収めるために掛ける値
inline int render(char const *plan, char const *wav, double seconds, double rate, double gain,
	std::function<void(int, int)> const &write, std::function<void(int *)> const &sample)
{
	std::vector<Event> ev;
	FILE *f = fopen(plan, "r");
	if (!f)
		return 3;
	Event e;
	while (fscanf(f, "%lf %x %x", &e.t, &e.a, &e.d) == 3)
		ev.push_back(e);
	fclose(f);

	int const n = int((seconds + .5) * rate);
	std::vector<int16_t> out(n * 2);
	size_t k = 0;
	for (int i = 0; i < n; i++)
	{
		for (; k < ev.size() && (ev[k].t + .5) * rate <= i; k++)
			write(int(ev[k].a), int(ev[k].d));
		int o[2];
		sample(o);
		for (int c = 0; c < 2; c++)
			out[i * 2 + c] = int16_t(std::min(std::max(int(std::lround(o[c] * gain)), -32768), 32767));
	}

	f = fopen(wav, "wb");
	if (!f)
		return 3;
	uint32_t const bytes = uint32_t(out.size() * 2), fs = uint32_t(rate);
	uint32_t const head[11] = { 0x46464952, 36 + bytes, 0x45564157, 0x20746d66, 16, 0x00020001, fs, fs * 4, 0x00100004, 0x61746164, bytes };
	fwrite(head, 4, 11, f);
	fwrite(out.data(), 2, out.size(), f);
	fclose(f);
	return 0;
}
