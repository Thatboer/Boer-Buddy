#pragma once
#include <string>
#include <cctype>
#include <initializer_list>

// Deliberately intercept explicit questions about the user's current PC, not
// generic advice, song recommendations, or commands to control applications.
namespace PcAwareness {
inline std::string intent(const std::string& input) {
    std::string q=" ";
    for(size_t i=0;i<input.size();++i){
        unsigned char c=input[i];
        if(c=='\'')continue;
        // Spoken/typed smart apostrophes: what’s, I’m, don’t.
        if(c==0xe2&&i+2<input.size()&&(unsigned char)input[i+1]==0x80&&
           ((unsigned char)input[i+2]==0x99||(unsigned char)input[i+2]==0x98)){i+=2;continue;}
        if(c<128&&std::isalnum(c))q+=char(std::tolower(c));
        else if(q.back()!=' ')q+=' ';
    }
    if(q.back()!=' ')q+=' ';
    auto any=[&](std::initializer_list<const char*> phrases){
        for(auto p:phrases)if(q.find(std::string(" ")+p+" ")!=std::string::npos)return true;
        return false;
    };
    if(any({"what should","which should","how do i","how can i","how to","recommend","can you open","could you open","close","launch","start playing","stop playing","play me","tell me a song","turn off","turn on","share my screen","record my screen","stream my screen","screen brightness","monitor refresh rate"}))return {};
    bool ask=any({"what","which","whats","list","show","tell","check","how much","how many","how is","can you see","do you know","who sings","is","are","am","look","read","describe","explain","inspect","analyze","analyse","help"});
    if(!ask)return {};
    if(any({"what","whats","how many","which","list","show"})&&any({"screen resolution","display resolution","monitor resolution","connected displays","connected monitors","monitors are connected","screens are connected","displays are connected","monitors do i have","screens do i have","displays do i have","how many screens","how many monitors","how many displays"}))return "displays";
    if(any({"listening to","watching right now","what am i watching","song am i","song is playing","song is on","track is playing","music is playing","music am i","music playing","now playing","currently playing song","whats playing","what is playing","what song is on","what track is on","what song am i on","what song is this","who sings this song","who is singing","what artist is playing"}))return "media";
    if(any({"game am i","game im playing","game is open","games are open","game is running","games are running","game is playing","am i playing a game","playing right now","what am i playing","what im playing","which game is open","game do i have open"})&&!any({"music","song","track"}))return "game";
    if(any({"what apps are in the background","background apps","apps in the background","applications in the background","programs in the background"}))return "background";
    if((any({"applications","apps","programs","windows","processes"})&&any({"open","running","on my pc","on my computer","in the background"}))||
        any({"whats open","what is open","is spotify open","is discord open","is chrome open","is firefox open","is steam open","is obs open","is minecraft open","is edge open","is notepad open"}))return "apps";
    if(any({"app am i using","application am i using","what is the current app","which app am i on","what window am i on","program am i using","what am i using","which app is focused","active window","active app","foreground","app is active","window is active","application is active","what app is this","what application is this"}))return "foreground";
    // Screen questions enter a separate reviewed, local-only visual flow.
    // They never initiate a capture or upload merely because text was entered.
    bool visual=any({"my screen","my desktop","my display","my monitor","my other screen","my second screen","on the screen","this screen","on my screens","on my monitors"});
    if(visual && !any({"record the screen","screenshot automatically","monitor continuously","screen size"}))return "screen";
    if(any({"cpu","ram","memory","disk","storage","battery","resource usage","pc performance","computer performance","pc stats","computer stats"})&&any({"my","current","right now","pc","computer","using","usage","used","left","free","battery"}))return "system";
    if(any({"what am i doing","what im doing","what is my pc doing","what my pc is doing","whats happening on my","what is happening on my","whats going on on my","what is going on on my","what can you see on my","can you see my computer","can you see my pc","what is on my computer","what is on my pc","whats on my computer","whats on my pc"}))return "overview";
    return {};
}
}
