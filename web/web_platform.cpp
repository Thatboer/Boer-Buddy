// Web platform for the exact BOER Buddy LVGL UI; no network or device access.
#include "platform.hpp"
#include "net.hpp"
#include "scene.hpp"
#include "chime.hpp"
#include <lvgl.h>
#include <emscripten.h>
#include <array>
#include <algorithm>
#include <cstring>
namespace {
EM_JS(void, web_stage, (int stage), { console.log('BOER startup stage',stage); });
alignas(64) std::array<uint16_t,800*480> frame{};
alignas(64) std::array<uint16_t,800*32> strip{};
int x=0,y=0;bool held=false,pending=false;
EM_JS(int, read_saved, (char* out,int cap), {
    try{
        const data=new TextEncoder().encode(localStorage.getItem('boer-native-web-settings-v1')||'');
        if(data.length>=cap)return 0;
        HEAPU8.set(data,out);HEAPU8[out+data.length]=0;return data.length;
    }catch(e){return 0;}
});
EM_JS(int, save_settings, (const char* p,int n), {
    try{localStorage.setItem('boer-native-web-settings-v1',new TextDecoder().decode(HEAPU8.subarray(p,p+n)));return 1;}catch(e){return 0;}
});
EM_JS(int, read_skin, (uint8_t* out,int cap), {
    try{
        const d=atob(localStorage.getItem('boer-native-web-skin-v1')||'');
        if(d.length!==8192&&d.length!==16384||d.length>cap)return 0;
        for(let j=0;j<d.length;j++)HEAPU8[out+j]=d.charCodeAt(j);
        return d.length;
    }catch(e){return 0;}
});
EM_JS(int, save_skin, (const uint8_t* p,int n), {
    try{let raw='';for(let i=0;i<n;i++)raw+=String.fromCharCode(HEAPU8[p+i]);localStorage.setItem('boer-native-web-skin-v1',btoa(raw));return 1;}catch(e){return 0;}
});
EM_JS(void, choose_skin, (), {
    const input=document.getElementById('skin-picker');input.value='';
    input.onchange=async()=>{
        const file=input.files&&input.files[0];if(!file)return;
        try{
            if(file.size>262144||!file.type.includes('png'))throw new Error('not a skin');
            const png=await createImageBitmap(file);
            if(![64,128,256].includes(png.width)||!(png.height===png.width||png.height===png.width/2)){png.close();throw new Error('bad dimensions');}
            const c=document.createElement('canvas');c.width=png.width;c.height=png.height;
            const context=c.getContext('2d',{willReadFrequently:true});context.drawImage(png,0,0);png.close();
            const bits=context.getImageData(0,0,c.width,c.height).data;
            const p=Module._malloc(bits.length);if(!p)throw new Error('out of memory');
            try{HEAPU8.set(bits,p);Module._boer_import_skin(p,c.width,c.height);}
            finally{HEAPU8.fill(0,p,p+bits.length);Module._free(p);}
        }catch(e){Module._boer_import_skin(0,0,0);}
        input.value='';
    };
    input.click();
});
EM_JS(void, display_frame, (const uint16_t* ptr), {
    const canvas=document.getElementById('buddy-canvas');
    if(!Module.boerContext){
        Module.boerContext=canvas.getContext('2d',{alpha:false});
        Module.boerImage=Module.boerContext.createImageData(800,480);
    }
    const rgba=Module.boerImage.data, pixels=HEAPU16, start=ptr>>1;
    for(let i=0,j=0;i<384000;i++,j+=4){
        const p=pixels[start+i],r=(p>>11)&31,g=(p>>5)&63,b=p&31;
        rgba[j]=(r<<3)|(r>>2);rgba[j+1]=(g<<2)|(g>>4);rgba[j+2]=(b<<3)|(b>>2);rgba[j+3]=255;
    }
    Module.boerContext.putImageData(Module.boerImage,0,0);
    canvas.dataset.ready='true';document.getElementById('loading').hidden=true;
});
EM_JS(void, report_page, (const char* name), {
    let end=name;while(HEAPU8[end])end++;
    const page=new TextDecoder().decode(HEAPU8.subarray(name,end));
    document.getElementById('buddy-canvas').dataset.page=page;
});
EM_JS(void, set_light,(int percent),{
    document.getElementById('buddy-canvas').style.filter='brightness('+percent+'%)';
});
EM_JS(int, play_chime,(const uint8_t* p,int count),{
    try{
        const ac=Module.boerAudio;
        if(!ac||ac.state!=='running')return 0;
        const length=Math.floor((count-44)/2),buffer=ac.createBuffer(1,length,22050),out=buffer.getChannelData(0);
        const d=new DataView(HEAPU8.buffer,p,count);
        for(let i=0;i<length;i++)out[i]=d.getInt16(44+i*2,true)/32768;
        const s=ac.createBufferSource();s.buffer=buffer;s.connect(ac.destination);s.start();return 1;
    }catch(e){return 0;}
});
void flush(lv_display_t* disp,const lv_area_t* a,uint8_t* bytes) {
    const int w=a->x2-a->x1+1;
    for(int row=a->y1;row<=a->y2;row++){
        std::memcpy(frame.data()+row*800+a->x1,bytes,w*2);bytes+=w*2;
    }
    const bool last=lv_display_flush_is_last(disp);
    lv_display_flush_ready(disp);
    if(last)display_frame(frame.data());
}
void loop(){
    static bool first=true;if(first)web_stage(6);
    App::tick();if(first)web_stage(7);lv_timer_handler();if(first)web_stage(8);report_page(App::page());first=false;
}
}
namespace Device {
void load(Settings& s){char data[4097]{};int n=read_saved(data,sizeof(data));if(n>0)decode(s,std::string(data,n));s.demo=true;s.voice=false;s.wake=false;s.localTime=true;}
bool save(const Settings& s){Settings local=s;local.demo=true;local.voice=false;local.wake=false;auto raw=encode(local);return raw.size()<=4096&&save_settings(raw.data(),int(raw.size()));}
void join(const std::string&,const std::string&){}
void light(int percent){set_light(std::clamp(percent,0,100));}
bool linked(){return true;} // The offline simulator supplies its own sample state.
std::string info(){return "800 x 480 / LVGL WebAssembly\nBrowser demo - no real PC or network access";}
bool chime(int percent){if(!percent)return true;auto audio=Chime::wave(percent);return play_chime(audio.data(),int(audio.size()));}
int chooseSkin(){choose_skin();return 0;}
bool saveSkin(){if(!Scene::hasSkin())return false;return save_skin(Scene::skinData(),64*Scene::skinHeight()*4);}
bool loadSkin(){std::array<uint8_t,16384> tmp{};int n=read_skin(tmp.data(),tmp.size());if(n<=0){Scene::clearSkin();return false;}return Scene::setSkin(tmp.data(),64,n/(64*4));}
// Layout-compatible Windows controls; intentionally never open OS services, network or apps.
bool chatgptConnect(){return false;}
bool startCompanion(){return false;}
bool openNetworkSettings(){return false;}
bool openIntegrations(){return false;}
std::string chooseApplication(){return {};}
bool captureScreen(std::vector<uint16_t>&,std::string&){return false;}
bool launchApplication(const std::string&){return false;}
}
int Net::request(const Job&,const Sink&){return 0;}
extern "C" {
EMSCRIPTEN_KEEPALIVE void boer_pointer(int xx,int yy,int down){
    x=std::clamp(xx,0,799);y=std::clamp(yy,0,479);
    if(!held&&down){pending=true;App::activity();}held=down!=0;if(held)App::activity();
}
EMSCRIPTEN_KEEPALIVE void boer_key(int code){App::key(uint32_t(code));}
EMSCRIPTEN_KEEPALIVE void boer_wheel(int dir){App::rotateFocus(std::clamp(dir,-10,10));}
EMSCRIPTEN_KEEPALIVE void boer_import_skin(const uint8_t* bytes,int w,int h){App::importWebSkin(bytes,w,h);}
}
int main(){
    web_stage(1);lv_init();web_stage(2);lv_tick_set_cb([]()->uint32_t{return uint32_t(emscripten_get_now());});
    auto display=lv_display_create(800,480);
    lv_display_set_color_format(display,LV_COLOR_FORMAT_RGB565);
    lv_display_set_buffers(display,strip.data(),nullptr,strip.size()*sizeof(uint16_t),LV_DISPLAY_RENDER_MODE_PARTIAL);
    lv_display_set_flush_cb(display,flush);web_stage(3);
    auto input=lv_indev_create();lv_indev_set_type(input,LV_INDEV_TYPE_POINTER);
    lv_indev_set_read_cb(input,[](lv_indev_t*,lv_indev_data_t* data){
        data->point={x,y};data->state=(pending||held)?LV_INDEV_STATE_PRESSED:LV_INDEV_STATE_RELEASED;
        data->continue_reading=pending&&!held;pending=false;
    });
    web_stage(4);App::start();web_stage(5);emscripten_set_main_loop(loop,0,0);return 0;
}
