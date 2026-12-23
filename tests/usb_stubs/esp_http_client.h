#pragma once
using esp_err_t=int;
using esp_http_client_handle_t=void*;
constexpr int ESP_OK=0, HTTP_EVENT_ON_DATA=1, HTTP_METHOD_POST=1;
struct esp_http_client_event_t {
    void* user_data;
    int event_id;
    esp_http_client_handle_t client;
    void* data;
    int data_len;
};
struct esp_http_client_config_t {
    const char* url;
    bool disable_auto_redirect;
    esp_err_t(*event_handler)(esp_http_client_event_t*);
    void* user_data;
    int timeout_ms;
};
extern unsigned wifiCalls;
inline esp_http_client_handle_t esp_http_client_init(const esp_http_client_config_t*) {
    ++wifiCalls; return reinterpret_cast<void*>(1);
}
inline void esp_http_client_set_header(esp_http_client_handle_t, const char*, const char*) {}
inline void esp_http_client_set_method(esp_http_client_handle_t,int) {}
inline void esp_http_client_set_post_field(esp_http_client_handle_t,const char*,int) {}
inline int esp_http_client_perform(esp_http_client_handle_t){return ESP_OK;}
inline int esp_http_client_get_status_code(esp_http_client_handle_t){return 200;}
inline void esp_http_client_cleanup(esp_http_client_handle_t){}
