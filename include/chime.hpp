#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>
namespace Chime {
// A soft three-note felt bell with a rounded onset and long natural tail. The volume
// scales the generated signal only, never the Windows mixer or system master.
inline std::vector<uint8_t> wave(int volume) {
    constexpr int rate=22050, count=rate*22/10;
    std::vector<uint8_t> out(44+count*2);
    auto tag=[&](int p,const char* t){for(int i=0;i<4;i++)out[p+i]=t[i];};
    auto le=[&](int p,uint32_t v,int n){for(int i=0;i<n;i++)out[p+i]=uint8_t(v>>(8*i));};
    tag(0,"RIFF");le(4,out.size()-8,4);tag(8,"WAVE");tag(12,"fmt ");
    le(16,16,4);le(20,1,2);le(22,1,2);le(24,rate,4);le(28,rate*2,4);
    le(32,2,2);le(34,16,2);tag(36,"data");le(40,count*2,4);
    const double gain=std::clamp(volume,0,100)*0.0020;
    for(int i=0;i<count;i++){
        double t=double(i)/rate,sample=0;
        constexpr double frequencies[]={329.628,415.305,493.883};
        constexpr double pi=3.141592653589793;
        for(int note=0;note<3;note++){
            double u=t-note*.32;if(u<0||u>1.55)continue;
            double attack=std::min(1.0,u/.075),tail=std::min(1.0,(1.55-u)/.38);
            double env=attack*attack*std::exp(-u*2.65)*tail*tail;
            double f=frequencies[note],phase=2*pi*f*u;
            sample+=env*(std::sin(phase)+.09*std::exp(-u*5)*std::sin(phase*2));
        }
        le(44+i*2,uint16_t(int16_t(std::clamp(sample*gain,-1.0,1.0)*32767)),2);
    }
    return out;
}
}
