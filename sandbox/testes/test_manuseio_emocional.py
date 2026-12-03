from pathlib import Path

from mente_laylay.especialistas.percepcao_inercial import interpretar_imu
from mente_laylay.emocoes.estado_incorporado import incorporar_experiencia,retrato_incorporado
from mente_laylay.autonomia.diretor_presenca import DiretorPresencaRuntime
from mente_laylay.autonomia.resposta_evento_runtime import RespostaEventoRuntime
from mente_laylay.cognicao.contrato_fala import construir_contrato_semantico_evento
from mente_laylay.memoria_mental.experiencia_corporal_runtime import ExperienciaCorporalRuntime
from mente_laylay.memoria_mental.estado_compartilhado_runtime import criar_estado_compartilhado_runtime
from sandbox.firmware_host import Firmware, compilar

def test_telemetria_episodio_e_deduplicacao():
    base="IMU 1 1 104 PRONTA 12 1 4500 0 0 0 1000 TOMBADA 152 "
    def cena(fase,evento,episodio):
        linha=base+f"{fase} {evento} 100 1 {episodio}"
        i=interpretar_imu(linha,1)
        i["recente"]=True
        d={"sessao":"abcd","transporte":"tcp","aplicacao_confirmada":True,"canal_autenticado":True,"imu":i}
        e={"ts":100.,"id":str(evento),"sessao":"abcd","origem":"executor_corpo","tipo":"episodio_sensorial",
           "familia":"manuseio_inercial","transporte_observado":"tcp","observacao_confirmada":True,
           "autoriza_execucao":False,"fase_manuseio":fase,"evento_manuseio":evento,"id_episodio_manuseio":episodio}
        return e,d
    e,d=cena("CURIOSA",1,1)
    m=incorporar_experiencia({},e,d,agora=100.)
    a=retrato_incorporado(m,agora=100.)
    e,d=cena("LATERAL",2,1)
    assert incorporar_experiencia(m,e,d,agora=100.)==m
    e,d=cena("PROTESTO_LATERAL",3,1)
    m=incorporar_experiencia(m,e,d,agora=100.)
    b=retrato_incorporado(m,agora=100.)
    assert b["frustracao"]>a["frustracao"]
    e,d=cena("PROTESTO_INVERTIDA",4,1)
    assert incorporar_experiencia(m,e,d,agora=100.)==m
    e,d=cena("CURIOSA",5,2)
    c=retrato_incorporado(incorporar_experiencia(m,e,d,agora=100.),agora=100.)
    assert c["frustracao"]>b["frustracao"]
    assert "id_episodio_manuseio" not in interpretar_imu(base+"CURIOSA 1 100 1",1)


def test_manuseio_persistente_protesta_uma_vez_e_perde_vigencia_ao_recompor():
    diag = {"sessao": "01234567", "aplicacao_confirmada": True, "conectado": True,
            "transporte": "serial"}
    corpo = ExperienciaCorporalRuntime(estado=criar_estado_compartilhado_runtime(),
                                      diagnostico_getter=lambda: diag)

    def observar(fase, evento, repeticoes=1, episodio=41, manuseio="TOMBADA"):
        diag["imu"] = interpretar_imu(
            f"IMU 1 1 104 PRONTA 12 1 4500 0 0 0 1000 {manuseio} 152 "
            f"{fase} {evento} 100 {repeticoes} {episodio}", 1)
        diag["imu"]["recente"] = True
        assert corpo.observar_inercial(diag, perfil="exploracao_chao")
        return corpo.candidato_presenca()

    assert observar("DESORIENTADA", 1, manuseio="POSSIVEL_LEVANTAMENTO") == {}
    assert observar("LATERAL", 2) == {}
    protesto = observar("PROTESTO_LATERAL", 3, repeticoes=2)
    assert protesto["observacao_corporal"]["tipo_observacao"] == "protesto_manuseio"
    assert corpo.evento_presenca_vigente(protesto)

    fila = []
    runtime = RespostaEventoRuntime(preparacao_prompt=None, modelo_llm=None,
                                   agendar_fala_proativa=lambda *args, **kwargs: fila.append(args) or True)
    turnos = []

    def iniciar_evento(evento):
        contrato = construir_contrato_semantico_evento(evento, turno={"id": "teste_manuseio"})
        turno = {"entrada_cognitiva": evento, "contrato_fala": contrato, "natureza_entrada": "evento",
                 "autoridade_usuario": False, "permissao_execucao": False, "autoriza_execucao": False}
        turnos.append(turno)
        return turno

    diretor = DiretorPresencaRuntime(processar_evento_cognitivo=iniciar_evento,
                                    processar_proposta_comunicativa=runtime.processar,
                                    validar_observacao=corpo.evento_presenca_vigente)
    decisao = diretor.considerar(protesto)
    assert decisao["status"] == "proposta_cognitiva", decisao
    assert decisao["contrato_fala"]["direcao_social"]["emocao"] == "brava"
    resultado = decisao["proposta_comunicativa"]
    assert resultado["agendada"] and not resultado["emissao_fisica"], resultado
    assert fila[0][0] == "presenca_corporal"
    assert fila[0][2:] == ("brava", 2)
    assert "firme de novo" in resultado["fala"]

    assert observar("PROTESTO_INVERTIDA", 4) == {}
    assert not corpo.evento_presenca_vigente(protesto)
    repouso = observar("RECOMPONDO", 5, manuseio="ESTAVEL")
    assert repouso["observacao_corporal"]["fase_manuseio"] == "RECOMPONDO"
    assert not runtime.processar(turnos[0], dominio="corpo",
        validar_vigencia=lambda: corpo.evento_presenca_vigente(protesto))["agendada"]
    assert len(fila) == 1
    novo = observar("RESMUNGO", 6, episodio=42, manuseio="POSSIVEL_LEVANTAMENTO")
    assert novo["chave"] != protesto["chave"]


def test_firmware_no_simulador_protesta_sem_tracao_quando_mudam_sua_postura(tmp_path):
    sketch = Path(__file__).resolve().parents[2] / "firmware/rosto_laylay"
    executavel, _ = compilar(sketch, tmp_path)
    firmware = Firmware(executavel)
    diag = {"sessao": "01234567", "aplicacao_confirmada": True, "conectado": True,
            "transporte": "simulado"}
    corpo = ExperienciaCorporalRuntime(estado=criar_estado_compartilhado_runtime(),
                                      diagnostico_getter=lambda: diag)
    sequencia_face = sequencia_imu = 0

    def amostrar(gravidade, quantidade):
        nonlocal sequencia_face
        for indice in range(quantidade):
            if indice % 10 == 0:
                sequencia_face += 1
                firmware.consultar(f"P FACE 1 01234567 {sequencia_face} 3 3 0 3500")
            linhas = firmware.consultar(f"S 20 400 1 {gravidade} 0 0 0")
            assert any(linha.startswith("E 0 0 ") for linha in linhas), linhas

    def observar():
        nonlocal sequencia_imu
        sequencia_imu += 1
        linhas = firmware.consultar(f"P IMU 1 {sequencia_imu}")
        imu = interpretar_imu(next(linha[2:] for linha in linhas if linha.startswith("R IMU ")), sequencia_imu)
        imu["recente"] = True
        diag["imu"] = imu
        assert corpo.observar_inercial(diag, perfil="exploracao_chao")
        return imu["fase_manuseio"], corpo.candidato_presenca()

    try:
        firmware.consultar("P HELLO 1 01234567")
        amostrar("0 0 1", 150)
        amostrar("0 1 0", 25)
        assert observar() == ("LATERAL", {})
        rosto_inicial = firmware.consultar("O")[0]
        amostrar("0 1 0", 130)
        fase, protesto = observar()
        assert fase == "PROTESTO_LATERAL"
        assert protesto["observacao_corporal"]["tipo_observacao"] == "protesto_manuseio"
        assert firmware.consultar("O")[0] != rosto_inicial
        linhas = firmware.consultar("P MOTOR 1 01234567 1 170 170 500")
        assert "R HAZARD 1 01234567 1 0 MANUSEIO" in linhas, linhas
        amostrar("0 0 -1", 20)
        assert observar() == ("PROTESTO_INVERTIDA", {})
        assert not corpo.evento_presenca_vigente(protesto)
        amostrar("0 0 1", 20)
        fase, recuperacao = observar()
        assert fase == "RECOMPONDO"
        assert recuperacao["observacao_corporal"]["fase_manuseio"] == fase
    finally:
        firmware.fechar()
