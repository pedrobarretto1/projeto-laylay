# Apresentação da Laylay Implementation Plan

**Objetivo.** Um pedido direto inicia a apresentação do TCC. A Laylay narra
as etapas e opera a página demonstrativa enquanto fala.

**Arquitetura.** A entrada passa pelo contrato do turno. A sessão e suas etapas
usam o quadro, a governança e o executor cooperativos existentes. O orquestrador
de fala anuncia cada etapa, a extensão confirma a ação na aba vinculada e o
cancelamento revoga as próximas ações.

**Escopo.** Página do TCC no loopback, rolagem demonstrativa e leitura local
de RAM. O slide do corpo explica o hardware. O movimento físico continua
sob a autorização do operador.

- [x] Reproduzir em teste a falta de uma apresentação iniciável por comando.
- [x] Ligar modalidade, sessão, governança, narração e navegação vinculada.
- [x] Verificar êxito, falhas, perda de foco, parada e confirmação de efeitos
  pelo caminho real do Chrome em um perfil isolado.
- [x] Atualizar o roteiro da apresentação para o comando único e o controle de parada.
