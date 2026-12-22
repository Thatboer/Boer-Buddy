#pragma once
#include <string>
#include <vector>
#include <cstdint>
namespace Vision {
inline std::string base64(const std::vector<uint8_t>& bytes) {
    const char* abc="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    std::string result;result.reserve((bytes.size()+2)/3*4);
    for(size_t i=0;i<bytes.size();i+=3){
        unsigned n=unsigned(bytes[i])<<16;
        if(i+1<bytes.size())n|=unsigned(bytes[i+1])<<8;
        if(i+2<bytes.size())n|=bytes[i+2];
        result+=abc[(n>>18)&63];result+=abc[(n>>12)&63];
        result+=i+1<bytes.size()?abc[(n>>6)&63]:'=';
        result+=i+2<bytes.size()?abc[n&63]:'=';
    }
    return result;
}
}
