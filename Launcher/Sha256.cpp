#include "System.h"

#include <array>
#include <cstring>
#include <fstream>

// FIPS 180-4.
namespace
{
constexpr std::array<uint32_t, 64> K = {
	0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
	0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
	0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
	0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2};

uint32_t Turn(uint32_t V, int N) { return V >> N | V << (32 - N); }

void Mix(std::array<uint32_t, 8>& State, const uint8_t* Block)
{
	uint32_t W[64];
	for (int i = 0; i < 16; ++i) W[i] = uint32_t(Block[i*4]) << 24 | uint32_t(Block[i*4+1]) << 16 | uint32_t(Block[i*4+2]) << 8 | Block[i*4+3];
	for (int i = 16; i < 64; ++i)
		W[i] = W[i-16] + (Turn(W[i-15], 7) ^ Turn(W[i-15], 18) ^ W[i-15] >> 3) + W[i-7] + (Turn(W[i-2], 17) ^ Turn(W[i-2], 19) ^ W[i-2] >> 10);
	auto V = State;
	for (int i = 0; i < 64; ++i)
	{
		const uint32_t A = V[7] + (Turn(V[4], 6) ^ Turn(V[4], 11) ^ Turn(V[4], 25)) + ((V[4] & V[5]) ^ (~V[4] & V[6])) + K[size_t(i)] + W[i];
		const uint32_t B = (Turn(V[0], 2) ^ Turn(V[0], 13) ^ Turn(V[0], 22)) + ((V[0] & V[1]) ^ (V[0] & V[2]) ^ (V[1] & V[2]));
		V = {A + B, V[0], V[1], V[2], V[3] + A, V[4], V[5], V[6]};
	}
	for (size_t i = 0; i < 8; ++i) State[i] += V[i];
}
}

std::string System::Sha256(const fs::path& File)
{
	std::ifstream In(File, std::ios::binary);
	if (!In) return {};
	std::array<uint32_t, 8> State = {0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};
	std::vector<char> Part(1 << 20);
	uint64_t Total = 0;
	uint8_t Tail[128] = {};
	size_t Left = 0;
	while (In.read(Part.data(), std::streamsize(Part.size())), In.gcount() > 0)
	{
		const size_t Got = size_t(In.gcount());
		const auto* Bytes = reinterpret_cast<const uint8_t*>(Part.data());
		Total += Got;
		size_t i = 0;
		for (; i + 64 <= Got; i += 64) Mix(State, Bytes + i);
		Left = Got - i;
		std::memcpy(Tail, Bytes + i, Left);
		if (Left) break;    // only the last part is not a whole number of blocks
	}
	if (In.bad()) return {};
	Tail[Left] = 0x80;
	const size_t End = Left + 9 > 64 ? 128 : 64;
	for (int i = 0; i < 8; ++i) Tail[End - 1 - size_t(i)] = uint8_t(Total * 8 >> (i * 8));
	for (size_t i = 0; i < End; i += 64) Mix(State, Tail + i);
	std::string Out;
	for (uint32_t Word : State) for (int i = 28; i >= 0; i -= 4) Out += "0123456789abcdef"[Word >> i & 15];
	return Out;
}
