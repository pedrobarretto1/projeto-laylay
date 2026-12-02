#include <cassert>
#include <cstdio>
#include <set>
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

uint32_t t=0,face=0,seq=0;
void amostra(int mm=500,float ay=0,float az=1) {
    tempoSimulado=t+=10;
    imu.incorporar(t,0,ay,az,0,0,0,motorEmUso());
    for(auto &s:distancias) {
        s.presente=s.amostra=true;s.erroI2c=false;s.status=0;s.mm=mm;s.medidaEm=t;
    }
}
void expressao(int emo,int n=3) {
    char linha[100];
    snprintf(linha,sizeof(linha),"FACE 1 01234567 %lu %d %d 0 3500",(unsigned long)++face,emo,n);
    processarLinha(linha);
}
void renovar(unsigned r) {
    char linha[100];
    snprintf(linha,sizeof(linha),"RKEEP 1 01234567 %lu %u",(unsigned long)seq,r);
    processarLinha(linha);
}
void iniciar() {
    char linha[100];
    snprintf(linha,sizeof(linha),"MOTOR 5 01234567 %lu 190 190 5000",(unsigned long)++seq);
    processarLinha(linha);
    assert(motorPendente);
}
void parar() {
    processarLinha("STOP");
    assert(!motorEmUso()&&niveisGpio[PINO_NSLEEP]==LOW);
    for(int pin:PINOS_MOTOR)assert(dutiesPwm[pin]==0);
}
int main() {
    Wire.extras[0x29]=Wire.extras[0x68]=true;
    Wire.registrosImu[0x75]=0x98;Wire.registrosImu[0x3F]=0x20;
    setup();
    for(int i=0;i<250;i++)amostra();
    assert(imu.calibrada && !imu.bloqueia(t));
    processarLinha("HELLO 1 01234567");
    std::set<std::string> assinaturas;
    for(int emo=0;emo<9;++emo) {
        expressao(emo);
        iniciar();
        int maximo=0,minimo=255,pausas=0,curvas=0;
        std::string assinatura;
        for(int i=0;i<500;++i) {
            amostra();
            if(i%40==0)expressao(emo);
            atualizarMotor(t);
            if(i%25==2)renovar(i/25+1);
            assert(motorAtivo && ackMotorEmitido);
            int e=tracaAtual.e,d=tracaAtual.d;
            assert(e>=0 && d>=0);
            if(e==0 && d==0)++pausas;
            else {assert(e>=170 && d>=170 && e<=230 && d<=230);maximo=max(maximo,max(e,d));minimo=min(minimo,min(e,d));}
            curvas+=e!=d;
            if(i%10==0) assinatura+=std::to_string(e)+","+std::to_string(d)+";";
        }
        assert(curvas>0);
        if(emo==0)assert(!pausas && maximo<=225);
        if(emo==2||emo==3||emo==5||emo==7)assert(pausas>0);
        assinaturas.insert(assinatura);
        printf("EMO %d: PWM ativo %d..%d, pausas %d/500, curvas %d/500\n",emo,minimo,maximo,pausas,curvas);
        parar();
    }
    assert(assinaturas.size()==9);
    // A new emotional route still obeys the original IMU guard.
    expressao(3);iniciar();
    for(int i=0;i<20;++i){amostra();atualizarMotor(t);}
    assert(motorAtivo);
    amostra(500,.8f,.6f);atualizarMotor(t);
    assert(!motorEmUso()&&niveisGpio[PINO_NSLEEP]==LOW);
    parar();
    puts("ROTAS_EMOCIONAIS_GREEN: 9 trajetorias distintas, STOP, piso, teto, IMU");
}
