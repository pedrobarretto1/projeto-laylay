#include <cassert>
#include <cstdio>
#define LAYLAY_IMU 1
#define LAYLAY_SENSORES_DISTANCIA 1
#define LAYLAY_SENSOR_BORDA 0
#define LAYLAY_PROTECAO_CORPORAL 1
#define LAYLAY_HABILITAR_MOTORES_BANCADA 1
#define LAYLAY_LIMITE_MOTOR_TESTE_MS 5000
#define LAYLAY_PWM_MINIMO_MOTOR 170
#define LAYLAY_PWM_MAXIMO_MOTOR 255
#define LAYLAY_POLARIDADE_MOTOR_ESQUERDO -1
#define LAYLAY_POLARIDADE_MOTOR_DIREITO -1
#include "../rosto_laylay.ino"
uint32_t t=0,seq=0;
int emo=0;
void tick(int frente,bool vigia=true,bool imovel=false,float ay=0,float az=1) {
    float gz=!imovel&&pwmEsquerdo*pwmDireito<0 ? (pwmEsquerdo>0?-120.f:120.f):0.f;
    tempoSimulado=t+=10;
    imu.incorporar(t,0,ay,az,0,0,gz,motorEmUso());
    for(auto &s:distancias){
        s.presente=s.amostra=true;s.erroI2c=false;s.status=0;s.mm=frente;s.medidaEm=t;
    }
    if(t%200==10){
        char linha[100];
        snprintf(linha,sizeof(linha),"FACE 1 01234567 %lu %d 3 0 3500",(unsigned long)++seq,emo);
        processarLinha(linha);
        snprintf(linha,sizeof(linha),"SENTRY 1 01234567 %lu %u 1200",(unsigned long)seq,unsigned(vigia));
        processarLinha(linha);
    }
    atualizarMotor(t);
}
int main(){
    Wire.extras[0x29]=Wire.extras[0x68]=true;
    Wire.registrosImu[0x75]=0x98;Wire.registrosImu[0x3F]=0x20;
    setup();
    for(int i=0;i<250;++i){
        tempoSimulado=t+=10;imu.incorporar(t,0,0,1,0,0,0,false);
        for(auto &s:distancias){s.presente=s.amostra=true;s.erroI2c=false;s.status=0;s.mm=500;s.medidaEm=t;}
    }
    assert(imu.calibrada&&!imu.bloqueia(t));
    processarLinha("HELLO 1 01234567");
    for(emo=0;emo<9;++emo){
        for(int j=0;j<100;++j)tick(500);
        assert(!buscaEsgotada);
        const auto perfil=perfilBuscaEmocional(emo);
        unsigned maxRodadas=0;int maxPWM=0;
        auto ate=t+22000;
        while(!buscaEsgotada && t<ate){
            tick(50);
            assert(pwmEsquerdo<=0||pwmDireito<=0);
            if(pwmEsquerdo*pwmDireito<0){
                maxPWM=max(maxPWM,abs(pwmEsquerdo));
                assert(abs(pwmEsquerdo)>=perfil.pwmMin && abs(pwmEsquerdo)<=perfil.pwmMax);
            }
            maxRodadas=max(maxRodadas,rodadasBusca);
        }
        if(!buscaEsgotada || maxRodadas!=perfil.rodadas || maxPWM!=perfil.pwmMax)
            printf("FAIL emo=%d fase=%s rodadas=%u PWM=%d limite=%u\n",emo,faseProtecao,maxRodadas,maxPWM,perfil.rodadas);
        assert(buscaEsgotada && maxRodadas==perfil.rodadas && maxPWM==perfil.pwmMax);
        assert(tentativasBuscaProtecao==perfil.rodadas && !motorEmUso());
        for(int j=0;j<150;++j){tick(50);assert(!motorEmUso()&&buscaEsgotada);}
        printf("EMO %d: %u tentativas, giro max %d, descanso confirmado\n",emo,maxRodadas,maxPWM);
        for(int j=0;j<200;++j)tick(500);
        assert(!buscaEsgotada&&!motorEmUso());
    }
    emo=3;
    auto ate=t+1500;
    while(strcmp(faseProtecao,"BUSCANDO")&&t<ate)tick(50);
    assert(!strcmp(faseProtecao,"BUSCANDO"));
    for(int j=0;j<5;++j)tick(50);
    processarLinha("STOP");
    for(int j=0;j<100;++j)tick(50,false);
    assert(!motorEmUso()&&!reflexoProtecaoAtivo());
    for(int j=0;j<100;++j)tick(500);
    ate=t+1500;
    while(strcmp(faseProtecao,"BUSCANDO")&&t<ate)tick(50);
    assert(!strcmp(faseProtecao,"BUSCANDO"));
    tick(50,true,false,.8f,.6f);
    assert(!motorEmUso());
    puts("BUSCA_EMOCIONAL_GREEN: nine profiles, finite attempts, no forward into wall, STOP, IMU");
}
