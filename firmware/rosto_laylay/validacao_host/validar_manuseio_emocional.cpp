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
int emo=0,nivelTeste=3;
void tick(float ay=0,float az=1) {
    tempoSimulado=t+=10;
    imu.incorporar(t,0,ay,az,0,0,0,motorEmUso());
    for(auto &s:distancias){
        s.presente=s.amostra=true;s.erroI2c=false;s.status=0;s.mm=500;s.medidaEm=t;
    }
    if(t%200==10){
        char linha[100];
        snprintf(linha,sizeof(linha),"FACE 1 01234567 %lu %d %d 0 3500",(unsigned long)++seq,emo,nivelTeste);
        processarLinha(linha);
    }
    atualizarMotor(t);
    atualizarReacaoManuseio(t);
    atualizarSomExpressivo(t);
}
int main(){
    Wire.extras[0x29]=Wire.extras[0x68]=true;
    Wire.registrosImu[0x75]=0x98;Wire.registrosImu[0x3F]=0x20;
    setup();
    for(int j=0;j<250;++j)tick();
    assert(imu.calibrada&&!imu.bloqueia(t));
    processarLinha("HELLO 1 01234567");
    for(emo=0;emo<9;++emo){
        for(int j=0;j<2100;++j)tick();
        auto perfil=perfilManuseio(emo);
        const auto id=episodioManuseio.idEpisodio;
        const auto limite=toleranciaManuseio(emo,3,1);
        const auto inicio=t+10;
        tick(1,0);
        while(t-inicio<limite){
            assert(!motorEmUso()&&manuseioBloqueiaMotor(t));
            assert(!episodioManuseio.protestando);
            tick(1,0);
        }
        assert(episodioManuseio.protestando);
        assert(!strcmp(episodioManuseio.fase,"PROTESTO_LATERAL"));
        assert(episodioManuseio.idEpisodio==id+1);
        for(int j=0;j<200;++j){tick(1,0);assert(!motorEmUso());}
        tick();
        assert(!strcmp(episodioManuseio.fase,"RECOMPONDO"));
        assert(episodioManuseio.idEpisodio==id+1);
        const auto retorno=t;
        while(t-retorno<perfil.recuperacao){assert(!motorEmUso());tick();}
        assert(!strcmp(episodioManuseio.fase,"TRANQUILA"));
        // Second episode is more impatient, not a replay of the first.
        tick(1,0);
        assert(episodioManuseio.idEpisodio==id+2);
        assert(episodioManuseio.repeticoes==2);
        assert(toleranciaManuseio(emo,3,2)<=limite);
        assert(!motorEmUso());
        tick();
        printf("EMO %d: protesto %u ms, recomposicao %u ms, repeticao e rodas bloqueadas\n",emo,limite,perfil.recuperacao);
    }
    // A 45 degree tilt is not lateral, but must also reach protest.
    emo=3;
    for(int j=0;j<2100;++j)tick();
    for(int j=0;j<160;++j)tick(.707f,.707f);
    assert(!strcmp(episodioManuseio.fase,"RESMUNGO") && !motorEmUso());
    processarLinha("STOP");
    assert(!motorEmUso());
    puts("MANUSEIO_EMOCIONAL_GREEN");
}
