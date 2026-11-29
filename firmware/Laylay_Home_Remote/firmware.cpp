#include <Arduino.h>
#include <WiFi.h>
#include <WebServer.h>
#include <Preferences.h>
#include <ESPmDNS.h>
#include <BLEDevice.h>
#include <BLEServer.h>
#include <BLEUtils.h>
#include <esp_system.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <time.h>
#include "remote_ca.h"
#include "painel.h"
#include "configuracao.h"

const int PINO_BOOT=9;
const int PINO_RELE=0, NIVEL_LIGADO=LOW, NIVEL_DESLIGADO=HIGH;
const char* UUID_SERVICO="a0c5d100-18c8-4fb2-98b7-0af81d123456";
const char* UUID_CONTROLE="a0c5d101-18c8-4fb2-98b7-0af81d123456";
struct Config { uint32_t magic; char ssid[33], senha[65], chave[19], nome[21]; };
const uint32_t MAGIC=0x4C483031;
Config atual={}, candidato={};
Preferences prefs;
WebServer servidor(80);
const char* headers[]={"X-Laylay-Key","X-Laylay-Setup","Origin"};
String apNome,apSenha,ipNovo,erro;
String gerarChave(){ char b[19]; snprintf(b,sizeof(b),"%08lX%08lX%02lX",(unsigned long)esp_random(),(unsigned long)esp_random(),(unsigned long)(esp_random()&255)); return String(b); }
bool temConfig=false, apAtivo=false, wifiOnline=false, nvsOk=false;
enum Fase { PARADO, CONECTANDO, SALVO, FALHA };
Fase fase=PARADO;
unsigned long inicio=0, salvoEm=0, reinicioEm=0, semWifiDesde=0, apDesde=0;
BLECharacteristic* caracteristica=nullptr;
SemaphoreHandle_t trava=nullptr;
volatile bool clienteConectado=false, reiniciarAnuncio=false;
bool releLigado=false;
volatile bool remotoPermitido=false;
bool configuracaoUsb=false;
const char* REMOTE_URL="https://laylay-home-remote.onrender.com";

bool wifiOk(){return WiFi.status()==WL_CONNECTED && WiFi.localIP()!=IPAddress(0,0,0,0);}
String json(const String &s){String r="\"";for(size_t i=0;i<s.length();i++){unsigned char c=s[i];if(c=='"'||c=='\\'){r+='\\';r+=(char)c;}else if(c<32){char b[7];snprintf(b,sizeof(b),"\\u%04x",c);r+=b;}else r+=(char)c;}return r+"\"";}
bool ascii(const String&s,size_t minLen,size_t maxLen){if(s.length()<minLen||s.length()>maxLen)return false;for(size_t i=0;i<s.length();i++)if((unsigned char)s[i]<33||(unsigned char)s[i]>126||s[i]=='|')return false;return true;}
bool nomeValido(const String&s){if(!s.length()||s.length()>20)return false;for(size_t i=0;i<s.length();i++)if((unsigned char)s[i]<32||(unsigned char)s[i]>126)return false;return true;}
void noCache(){servidor.sendHeader("Cache-Control","no-store");servidor.sendHeader("X-Content-Type-Options","nosniff");servidor.sendHeader("X-Frame-Options","DENY");}
bool origemOk(){String o=servidor.header("Origin");return !o.length()||o==String("http://")+servidor.hostHeader();}
bool pelaAP(){return apAtivo && servidor.client().localIP()==WiFi.softAPIP();}
bool autorizado(){return temConfig&&origemOk()&&servidor.header("X-Laylay-Key")==atual.chave;}
bool setupOk(bool post=false){if(!pelaAP()||(post&&(!origemOk()||servidor.header("X-Laylay-Setup")!="1"))){servidor.send(403,"text/plain","Use a rede de configuracao do ESP32");return false;}return true;}
void iniciarAP(){remotoPermitido=false;if(apAtivo)return;WiFi.mode(WIFI_AP_STA);apAtivo=WiFi.softAP(apNome.c_str(),apSenha.c_str());apDesde=millis();if(apAtivo){Serial.println("Rede de configuracao: "+apNome);Serial.println("Senha da rede: "+apSenha);Serial.println("Abra http://"+WiFi.softAPIP().toString());}else Serial.println("Falha ao iniciar AP");}
void pararAP(){if(!apAtivo)return;WiFi.softAPdisconnect(true);WiFi.mode(WIFI_STA);apAtivo=false;fase=PARADO;}
String estadoOuComando(char acao,bool atualizarBLE){xSemaphoreTake(trava,portMAX_DELAY);if(acao=='1'||acao=='0'){releLigado=acao=='1';digitalWrite(PINO_RELE,releLigado?NIVEL_LIGADO:NIVEL_DESLIGADO);}String s=releLigado?"1":"0";if(atualizarBLE&&caracteristica)caracteristica->setValue(s.c_str());xSemaphoreGive(trava);return s;}
class EventosServidor:public BLEServerCallbacks{void onConnect(BLEServer*)override{clienteConectado=true;}void onDisconnect(BLEServer*)override{clienteConectado=false;reiniciarAnuncio=true;}};
class EventosControle:public BLECharacteristicCallbacks{void onWrite(BLECharacteristic*c)override{String t=c->getValue().c_str();String p=String(atual.chave)+"|";if(t==p+"1")estadoOuComando('1',true);else if(t==p+"0")estadoOuComando('0',true);else c->setValue("ERRO");}};
void iniciarBLE(){BLEDevice::init(atual.nome);BLEServer*s=BLEDevice::createServer();s->setCallbacks(new EventosServidor());BLEService* svc=s->createService(UUID_SERVICO);caracteristica=svc->createCharacteristic(UUID_CONTROLE,BLECharacteristic::PROPERTY_READ|BLECharacteristic::PROPERTY_WRITE);caracteristica->setCallbacks(new EventosControle());caracteristica->setValue("0");svc->start();BLEAdvertising*adv=BLEDevice::getAdvertising();adv->addServiceUUID(UUID_SERVICO);adv->setScanResponse(true);BLEDevice::startAdvertising();Serial.println("Bluetooth pronto: "+String(atual.nome));}
void iniciarWiFi(const Config& c){WiFi.setAutoReconnect(false);WiFi.disconnect(false,false);WiFi.begin(c.ssid,c.senha[0]?c.senha:nullptr);}

void prepararTrocaWiFi(const String& rede,const String& senha,const String& chave,const String& nome,bool usb){
  candidato={}; candidato.magic=MAGIC;
  rede.toCharArray(candidato.ssid,sizeof(candidato.ssid));
  senha.toCharArray(candidato.senha,sizeof(candidato.senha));
  chave.toCharArray(candidato.chave,sizeof(candidato.chave));
  nome.toCharArray(candidato.nome,sizeof(candidato.nome));
  erro=""; ipNovo=""; inicio=millis(); fase=CONECTANDO; configuracaoUsb=usb;
  remotoPermitido=false;
  if(wifiOnline){MDNS.end();wifiOnline=false;}
}

bool decodificarCampoUsb(const String& hex,size_t maximo,String& texto){
  if(hex.length()%2||hex.length()>maximo*2)return false;
  for(size_t i=0;i<hex.length();i+=2){
    char c[3]={hex[i],hex[i+1],0};
    if(strspn(c,"0123456789abcdefABCDEF")!=2)return false;
    char valor=(char)strtoul(c,nullptr,16);
    if(!valor)return false;
    texto+=valor;
  }
  return true;
}

void tratarConfiguracaoUsb(const String& linha){
  if(linha=="HOME_HELLO 1"){Serial.println("HOME_READY 1");return;}
  if(!linha.startsWith("HOME_WIFI 1 "))return;
  if(fase==CONECTANDO||fase==SALVO){Serial.println("HOME_WIFI 1 BUSY");return;}
  if(!nvsOk||!temConfig){Serial.println("HOME_WIFI 1 UNPAIRED");return;}
  const int a=linha.indexOf('|',12), b=a<0?-1:linha.indexOf('|',a+1);
  if(a<0||b<0||linha.substring(12,a)!=atual.chave){Serial.println("HOME_WIFI 1 DENIED");return;}
  String rede,senha;
  if(!decodificarCampoUsb(linha.substring(a+1,b),32,rede)||!rede.length()
     ||!decodificarCampoUsb(linha.substring(b+1),63,senha)||(senha.length()&&senha.length()<8)){
    Serial.println("HOME_WIFI 1 INVALID");return;
  }
  prepararTrocaWiFi(rede,senha,atual.chave,atual.nome,true);
  Serial.println("HOME_WIFI 1 TESTING");
  iniciarWiFi(candidato);
}

void lerConfiguracaoUsb(){
  static String linha;
  static bool descartando=false;
  for(unsigned i=0;i<240&&Serial.available();i++){
    const int c=Serial.read();
    if(c=='\n'){
      if(!descartando)tratarConfiguracaoUsb(linha);
      linha=""; descartando=false;
    }else if(c!='\r'&&!descartando){
      if(linha.length()>=230){linha="";descartando=true;}
      else linha+=(char)c;
    }
  }
}

// A chave exclusiva da placa identifica o dispositivo. Nenhuma senha Wi-Fi sai do ESP32.
int remotePost(const char* path,const String& payload,String& result){
  WiFiClientSecure client; client.setCACert(REMOTE_CA); client.setHandshakeTimeout(5);
  HTTPClient http; http.setConnectTimeout(3000); http.setTimeout(3500);
  if(!http.begin(client,String(REMOTE_URL)+path)) return -1;
  http.addHeader("Content-Type","text/plain"); http.addHeader("X-Laylay-Key",atual.chave);
  int code=http.POST(payload); if(code==200){int n=http.getSize(); if(n>=0&&n<=64)result=http.getString();else code=-1;}
  http.end(); return code;
}
void remotoTask(void*){
  bool ntp=false, anunciado=false;
  unsigned long espera=2500;
  for(;;){
    if(!remotoPermitido||!wifiOk()){anunciado=false;vTaskDelay(pdMS_TO_TICKS(1000));continue;}
    if(!ntp){configTime(0,0,"pool.ntp.org","time.google.com");ntp=true;}
    if(time(nullptr)<1700000000){vTaskDelay(pdMS_TO_TICKS(2000));continue;}
    String resposta; unsigned long inicioPedido=millis();
    int rc=remotePost("/api/device",estadoOuComando('S',false),resposta);
    if(rc==200){
      if(!anunciado){Serial.println("Laylay Home remoto conectado.");anunciado=true;}
      espera=2500;
      // Nunca executa uma resposta atrasada ou recebida durante reconfiguracao.
      if(remotoPermitido&&wifiOk()&&millis()-inicioPedido<3000&&resposta.length()==26&&resposta[24]=='|'&&(resposta[25]=='0'||resposta[25]=='1')){
        bool idOk=true; for(int i=0;i<24;i++){char c=resposta[i];if(!((c>='0'&&c<='9')||(c>='a'&&c<='f')))idOk=false;}
        if(idOk){String estado=estadoOuComando(resposta[25],true);String ign;remotePost("/api/ack",resposta.substring(0,25)+estado,ign);}
      }
    }else{if(anunciado){Serial.println("Laylay Home remoto desconectado.");anunciado=false;}espera=min(30000UL,espera*2);}
    vTaskDelay(pdMS_TO_TICKS(espera));
  }
}

void rotas(){servidor.collectHeaders(headers,3);
 servidor.on("/",HTTP_GET,[](){noCache();if(pelaAP()){servidor.send_P(200,"text/html; charset=utf-8",CONFIGURACAO);}else if(temConfig){servidor.send_P(200,"text/html; charset=utf-8",PAGINA);}else servidor.send(403,"text/plain","Conecte-se a rede de configuracao");});
 servidor.on("/api/rele",HTTP_POST,[](){noCache();if(!autorizado()||pelaAP()){servidor.send(401,"text/plain","ERRO");return;}if(fase==CONECTANDO||fase==SALVO){servidor.send(409,"text/plain","Configuracao em andamento");return;}String a=servidor.arg("plain");if(a!="0"&&a!="1"&&a!="S"){servidor.send(400,"text/plain","ERRO");return;}servidor.send(200,"text/plain",estadoOuComando(a[0],true));});
 servidor.on("/api/setup/abrir",HTTP_POST,[](){noCache();if(!autorizado()||pelaAP()){servidor.send(401,"text/plain","Chave incorreta");return;}if(fase==CONECTANDO||fase==SALVO){servidor.send(409,"text/plain","Configuracao em andamento");return;}iniciarAP();if(!apAtivo){servidor.send(503,"text/plain","Falha no AP");return;}apDesde=millis();servidor.send(200,"application/json","{\"rede\":"+json(apNome)+",\"senha\":"+json(apSenha)+",\"ip\":"+json(WiFi.softAPIP().toString())+"}");});
 servidor.on("/api/setup/redes",HTTP_GET,[](){noCache();if(!setupOk())return;if(fase==CONECTANDO||fase==SALVO){servidor.send(409,"text/plain","Aguarde");return;}int n=WiFi.scanNetworks();if(n<0){servidor.send(503,"text/plain","Falha na busca");return;}String out="[";for(int i=0;i<n;i++){String s=WiFi.SSID(i);if(!s.length())continue;if(out.length()>1)out+=',';out+="{\"ssid\":"+json(s)+",\"rssi\":"+String(WiFi.RSSI(i))+",\"aberta\":"+(WiFi.encryptionType(i)==WIFI_AUTH_OPEN?"true":"false")+"}";}out+=']';WiFi.scanDelete();servidor.send(200,"application/json",out);});
 servidor.on("/api/setup/status",HTTP_GET,[](){noCache();if(!setupOk())return;int p=fase==SALVO?100:fase==CONECTANDO?min(95UL,5UL+(millis()-inicio)*90UL/30000UL):0;const char* f=fase==CONECTANDO?"conectando":fase==SALVO?"salvo":fase==FALHA?"erro":"pronto";servidor.send(200,"application/json","{\"fase\":"+json(f)+",\"progresso\":"+String(p)+",\"ip\":"+json(ipNovo)+",\"erro\":"+json(erro)+",\"nome\":"+json(temConfig?atual.nome:"Laylay Home")+",\"ssid\":"+json(temConfig?atual.ssid:"")+"}");});
 servidor.on("/api/setup/salvar",HTTP_POST,[](){noCache();if(!setupOk(true))return;if(fase==CONECTANDO||fase==SALVO){servidor.send(409,"text/plain","Aguarde");return;}String s=servidor.arg("ssid"),w=servidor.arg("senha"),k=temConfig?String(atual.chave):gerarChave(),n=servidor.arg("nome");if(!nvsOk){servidor.send(503,"text/plain","Memoria NVS indisponivel");return;}if(!s.length()||s.length()>32||(w.length()&&(w.length()<8||w.length()>63))||!ascii(k,16,18)||!nomeValido(n)){servidor.send(400,"text/plain","Confira SSID, senha Wi-Fi e nome (ate 20 ASCII).");return;}prepararTrocaWiFi(s,w,k,n,false);servidor.send(202,"text/plain","Iniciado");iniciarWiFi(candidato);});
 servidor.on("/api/setup/parear",HTTP_POST,[](){noCache();if(!setupOk(true))return;if(fase==CONECTANDO||(!temConfig&&fase!=SALVO)){servidor.send(409,"text/plain","Salve a rede primeiro");return;}const Config& c=fase==SALVO?candidato:atual;servidor.send(200,"application/json","{\"chave\":"+json(c.chave)+",\"ip\":"+json(fase==SALVO?ipNovo:WiFi.localIP().toString())+"}");});
 servidor.on("/api/setup/reiniciar",HTTP_POST,[](){noCache();if(!setupOk(true))return;if(fase!=SALVO){servidor.send(409,"text/plain","Nada salvo");return;}servidor.send(200,"text/plain","Reiniciando");reinicioEm=millis()+1200;});
 servidor.onNotFound([](){servidor.send(404,"text/plain","Nao encontrado");});servidor.begin();}
void firmwareSetup(){Serial.begin(115200);digitalWrite(PINO_RELE,NIVEL_DESLIGADO);pinMode(PINO_RELE,OUTPUT);pinMode(PINO_BOOT,INPUT_PULLUP);trava=xSemaphoreCreateMutex();if(!trava)return;WiFi.persistent(false);WiFi.mode(WIFI_STA);nvsOk=prefs.begin("laylayhome",false);if(nvsOk&&prefs.getBytesLength("config")==sizeof(atual)){prefs.getBytes("config",&atual,sizeof(atual));temConfig=atual.magic==MAGIC&&atual.ssid[32]==0&&atual.senha[64]==0&&atual.chave[18]==0&&atual.nome[20]==0&&ascii(atual.chave,16,18)&&nomeValido(atual.nome)&&atual.ssid[0];}char nome[32];snprintf(nome,sizeof(nome),"Laylay-Setup-%06lX",(unsigned long)(ESP.getEfuseMac()&0xFFFFFF));apNome=nome;if(nvsOk)apSenha=prefs.getString("ap-pass","");if(apSenha.length()!=16){char senha[17];snprintf(senha,sizeof(senha),"%08lX%08lX",(unsigned long)esp_random(),(unsigned long)esp_random());apSenha=senha;if(nvsOk)prefs.putString("ap-pass",apSenha);}Serial.println("Rede de configuracao: "+apNome+" / senha: "+apSenha);rotas();if(temConfig){iniciarBLE();iniciarWiFi(atual);if(xTaskCreate(remotoTask,"laylay_remote",12288,nullptr,1,nullptr)!=pdPASS)Serial.println("Falha ao criar tarefa remota");WiFi.setAutoReconnect(true);semWifiDesde=millis();}else iniciarAP();}
void firmwareLoop(){if(!trava){delay(1000);return;}lerConfiguracaoUsb();servidor.handleClient();if(reiniciarAnuncio&&!clienteConectado){reiniciarAnuncio=false;BLEDevice::startAdvertising();}static unsigned long bootDesde=0; static bool bootTratado=false;
 if(digitalRead(PINO_BOOT)==LOW){if(!bootDesde)bootDesde=millis();if(!bootTratado&&millis()-bootDesde>=3000){bootTratado=true;if(fase!=CONECTANDO&&fase!=SALVO){iniciarAP();apDesde=millis();}}}else{bootDesde=0;bootTratado=false;}
 if(fase==CONECTANDO){if(wifiOk()&&WiFi.SSID()==candidato.ssid){if(prefs.putBytes("config",&candidato,sizeof(candidato))==sizeof(candidato)){ipNovo=WiFi.localIP().toString();fase=SALVO;salvoEm=millis();Serial.println("Configuracao salva. Novo IP: "+ipNovo);}else{erro="Falha ao gravar memoria";fase=FALHA;}}else if(millis()-inicio>=30000){erro="Nao conectou em 30 segundos. Confira a senha e a rede.";fase=FALHA;}if(fase==FALHA){memset(&candidato,0,sizeof(candidato));WiFi.disconnect(false,false);if(temConfig){iniciarWiFi(atual);WiFi.setAutoReconnect(true);}apDesde=millis();}}
 if(configuracaoUsb&&fase==SALVO){
   memcpy(atual.ssid,candidato.ssid,sizeof(atual.ssid));
   memcpy(atual.senha,candidato.senha,sizeof(atual.senha));
   memset(&candidato,0,sizeof(candidato));
   if(apAtivo)pararAP();
   fase=PARADO; configuracaoUsb=false;
   WiFi.setAutoReconnect(true);
   Serial.println("HOME_WIFI 1 SAVED "+ipNovo);
 }else if(configuracaoUsb&&fase==FALHA){
   configuracaoUsb=false;
   Serial.println("HOME_WIFI 1 FAILED");
 }
 if(fase==SALVO&&!reinicioEm&&millis()-salvoEm>=90000)reinicioEm=millis();if(reinicioEm&&((int32_t)(millis()-reinicioEm)>=0)){estadoOuComando('0',true);ESP.restart();}
 if(fase!=CONECTANDO&&fase!=SALVO&&temConfig){if(wifiOk()){if(!wifiOnline){wifiOnline=true;Serial.println("Abra http://"+WiFi.localIP().toString());if(MDNS.begin("laylay-home")){MDNS.addService("http","tcp",80);Serial.println("http://laylay-home.local");}}semWifiDesde=millis();if(apAtivo&&millis()-apDesde>300000)pararAP();}else{if(wifiOnline){wifiOnline=false;MDNS.end();semWifiDesde=millis();}if(!apAtivo&&millis()-semWifiDesde>25000)iniciarAP();}}remotoPermitido=temConfig&&!apAtivo&&fase!=CONECTANDO&&fase!=SALVO&&wifiOk();delay(5);}
