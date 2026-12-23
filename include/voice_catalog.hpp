#pragma once
#include <string>
namespace VoiceCatalog {
constexpr const char* ids[]={"pocket_alba","pocket_anna","pocket_mary","pocket_vera","pocket_charles","pocket_michael","pocket_george"};
constexpr const char* names[]={"Alba","Anna","Mary","Vera","Charles","Michael","George"};
constexpr int count=7;
inline int index(const std::string& id){
    for(int i=0;i<count;i++)if(id==ids[i])return i;
    return -1;
}
} // namespace VoiceCatalog
