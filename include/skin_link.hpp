#pragma once
#include <string>
#include <cstdint>
#include <cstring>
#include <utility>
namespace SkinLink {
constexpr size_t maxBytes=7+24+64*64*4;
struct Packet {
    const uint8_t* pixels=nullptr;
    int height=0;
    bool slim=false;
    std::string name;
};
inline bool parse(const std::string& raw,Packet& result){
    if(raw.size()<7||raw.size()>maxBytes||memcmp(raw.data(),"BSK2",4))return false;
    const auto* data=reinterpret_cast<const uint8_t*>(raw.data());
    int h=data[4],slim=data[5],len=data[6];
    if((h!=32&&h!=64)||slim>1||len<1||len>24||raw.size()!=7u+len+64u*h*4u)return false;
    std::string name=raw.substr(7,len);
    if(name.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 _-")!=std::string::npos||
        name.find_first_not_of(' ')==std::string::npos)return false;
    result={data+7+len,h,slim!=0,std::move(name)};
    return true;
}
} // namespace SkinLink
