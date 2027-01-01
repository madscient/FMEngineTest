// YM2414-LLE（GPL-2.0-or-later。このリポジトリには入れない）を、番地とデータの書き込みと、左右の DAC の値で使う
#pragma once
#include <cstdint>
#include <cstdlib>
extern "C" {
#include "opz_lle.h"
}

class OpzLle
{
public:
	OpzLle() : c(static_cast<ym2414_t *>(calloc(1, sizeof(ym2414_t))))
	{
		c->input.n_cs = c->input.n_wr = c->input.n_rd = 1;
		c->input.n_ic = 0;
		clocks(4096);
		c->input.n_ic = 1;
	}
	~OpzLle() { free(c); }
	OpzLle(OpzLle const &) = delete;

	// 64 クロックで 1 標本
	void clocks(int n)
	{
		while (n-- > 0)
		{
			for (int half = 0; half < 2; half++)
			{
				OPZLLE_Clock(c, half);
				if (c->o_sy && !sy)
					bits = bits << 1 | (c->o_so & 1);
				int const s1 = c->o_sh1, s2 = !c->o_sh2_pull;
				if (!s1 && sh1)
					right = decode(bits);
				if (!s2 && sh2)
					left = decode(bits);
				sy = c->o_sy, sh1 = s1, sh2 = s2;
			}
		}
	}
	// 24 クロックかかる
	void bus(int a0, int d)
	{
		c->input.a0 = a0;
		c->input.data = d;
		c->input.n_cs = c->input.n_wr = 0;
		clocks(8);
		c->input.n_cs = c->input.n_wr = 1;
		clocks(16);
	}
	int left = 0, right = 0;

private:
	// DAC に送る、指数 3 ビットと仮数 10 ビットの列
	static int decode(uint32_t w)
	{
		int const e = (w >> 2 & 1) | (w >> 1 & 1) << 1 | (w & 1) << 2;
		int m = 0;
		for (int i = 0; i < 10; i++)
			m |= (w >> (12 - i) & 1) << i;
		return ((m - 512) << e) >> 1;
	}
	ym2414_t *c;
	uint32_t bits = 0;
	int sy = 0, sh1 = 0, sh2 = 0;
};
