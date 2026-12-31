#pragma once
#include <string>
#include <cctype>
#include <initializer_list>

// Deliberately intercept explicit questions about the user's current PC, not
// generic advice, song recommendations, or commands to control applications.
namespace PcAwareness {
inline std::string intent(const std::string& input) {
    std::string q=" ";
    for(unsigned char c:input) {
        if(c=='\'')continue;
        if(c<128&&std::isalnum(c))q+=char(std::tolower(c));
        else if(q.back()!=' ')q+=' ';
    }
    if(q.back()!=' ')q+=' ';
    auto any=[&](std::initializer_list<const char*> phrases){
        for(auto p:phrases)if(q.find(std::string(" ")+p+" ")!=std::string::npos)return true;
        return false;
    };
    if(any({"what should","which should","how do i","how can i","how to","recommend","can you open","could you open","close","launch","start playing","stop playing","play me","tell me a song"}))return {};
    bool ask=any({"what","which","whats","list","show","tell","check","how much","how many","how is","can you see","do you know"});
    if(!ask)return {};
    if(any({"listening to","watching right now","what am i watching","song am i","song is playing","song is on","track is playing","music is playing","music am i","music playing","now playing","currently playing song","whats playing","what is playing","what song is on","what track is on","what song am i on","what song is this"}))return "media";
    if(any({"game am i","game im playing","game is open","games are open","game is running","games are running","game is playing","what game","which game","playing right now","what am i playing","what im playing"})&&!any({"music","song","track"}))return "game";
    if(any({"applications","apps","programs","windows","processes"})&&any({"open","running","on my pc","on my computer","in the background"}))return "apps";
    if(any({"app am i using","application am i using","program am i using","what am i using","which app is focused","active window","active app","foreground","app is active","window is active","application is active"}))return "foreground";
    if(any({"cpu","ram","memory","disk","storage","battery","resource usage","pc performance","computer performance","pc stats","computer stats"})&&any({"my","current","right now","pc","computer","using","usage","used","left","free","battery"}))return "system";
    if(any({"what am i doing","what im doing","what is my pc doing","what my pc is doing","whats happening on my","what is happening on my","whats going on on my","what is going on on my","what can you see on my","can you see my computer","can you see my pc","what is on my computer","what is on my pc","whats on my computer","whats on my pc"}))return "overview";
    return {};
}
}
