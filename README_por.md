<!-- =============================================================================
SYNWAVE-TEST
Copyright (C) JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
GPL-3.0-or-later - see LICENSE
============================================================================= -->

<p align="center">
  <img src="images/SYNWAVE_BANNER.svg" alt="SYNWAVE-TEST banner" width="100%">
</p>

# SYNWAVE-TEST

<p align="center">
  <a href="README.md">English</a> |
  <a href="README_spa.md">Español</a> |
  <a href="README_deu.md">Deutsch</a> |
  <a href="README_fra.md">Français</a> |
  <a href="README_ita.md">Italiano</a> |
  <a href="README_jpn.md">日本語</a> |
  <a href="README_zho.md">简体中文</a> |
  <b>Português</b>
</p>

**Simuladores, vetores de conformidade e bancadas de ensaio para todo o ecossistema.**

<p align="center">
  <img src="https://img.shields.io/badge/License-GPL%203.0--or--later-D90429.svg" alt="GPL-3.0-or-later">
  <img src="https://img.shields.io/badge/Language-Python-5E656E.svg" alt="Language: Python">
  <img src="https://img.shields.io/badge/Version-0.0.6-D90429.svg" alt="Version: 0.0.6">
  <img src="https://img.shields.io/badge/Maturity-scaffolding-0B0B0D.svg" alt="Maturity: scaffolding">
</p>

---

**Estado real:** Este repositório está numa fase inicial. Só está implementado o indicado abaixo e nada foi executado em hardware real SYNWAVE.

---

## 📋 Resumo

| | |
|---|---|
| Versão | `0.0.6` |
| Maturidade | Fase inicial |
| Tecnologia | Python 3.11+ |
| Destino | Computador de desenvolvimento e CI |
| Licença | GPL-3.0-or-later |
| Testes | 271 (`unittest`) |

## 📡 O que é

Simuladores, vetores de conformidade e bancadas de ensaio para todo o ecossistema.

O SYNWAVE é um projeto de emissor e excitador digital FM (87-108 MHz) e DAB (174-230 MHz) com saída RF de baixo nível para amplificadores externos. São objetivos de desenho, não valores medidos.

## 🧩 Arquitetura

<p align="center">
  <img src="images/architecture.svg" alt="Arquitetura" width="100%">
</p>

Substitui o hardware que ainda não existe. Uma simulação nunca conta como prova do comportamento em RF.

### Ao lado dos programas da comunidade

A cadeia DAB do SYNWAVE é executada ao lado do ODR-DabMux, ODR-DabMod, etisnoop, dablin, welle.io, dab2eti e eti-cmdline sobre os mesmos dados simulados, função a função: [COMMUNITY.md](https://github.com/JuanenRac/SYNWAVE-TEST/blob/main/docs/COMMUNITY.md). A execução pode ser repetida porque as versões estão fixadas: os commits do SYNWAVE em [pins.json](https://github.com/JuanenRac/SYNWAVE-TEST/blob/main/tools/community/pins.json), os do etisnoop e do ODR-AudioEnc em [setup.sh](https://github.com/JuanenRac/SYNWAVE-TEST/blob/main/tools/community/setup.sh), os do dab2eti e do eti-cmdline em [build_others.sh](https://github.com/JuanenRac/SYNWAVE-RF-ANALYZER/blob/main/tests/chain/build_others.sh); os outros programas da comunidade são os pacotes do Ubuntu 24.04, listados no fim da página.

A página mede tempo de processador, não memória. O valor de memória vem de um ensaio à parte num Raspberry Pi CM5: com dez estações, o serviço de estações usou cerca de 1,5 GB de memória e dois dos quatro núcleos.

## 🔧 O que existe hoje

Um simulador com semente da telemetria de um módulo de potência, com falhas, e um modelo de emissor com três andares de potência, ligação de silenciamento, sinal de vida, interbloqueio e sensor de temperatura, com latências e falhas injetadas segundo um calendário. Um contrato (versão 1) que exprime observações e comandos como dados simples, validados nos dois lados, e um controlador de referência que o cumpre, de modo que os cenários de integração não precisam de nenhum outro repositório (no processo ou por um encadeamento). Uma bancada de ensaio com um emissor simulado: uma máquina de estados com supervisor percorrida por oito cenários, entre eles a inibição de RF por hardware que prevalece sobre qualquer comando, a perda de telemetria, a ROE alta com redução de potência e uma carga aberta que provoca uma falha. Um verificador de segurança passa cada cenário por muitas sementes, e uma linha de comandos lista-os e executa-os. Os parâmetros estão em ficheiros de configuração lidos de forma estrita. Nada emite e os números são ilustrativos. Com testes. Tem ainda um equipamento completo simulado com cenários de falha (entradas de áudio, multiplex DAB, RDS, cadeia do emissor, proteções do amplificador e da alimentação, referência de tempo), que pode ser servido neste computador com as rotas HTTP e os tópicos MQTT dos contratos do servidor e comparado de ponta a ponta com o SYNWAVE-SERVER, e testes de aceitação de caixa negra do servidor. Nenhuma rota arma nem emite.

## 📸 Capturas de ecrã

Saída real dos comandos apresentados, desenhada como imagem por `tools/screenshots.py` (workflow `Screenshots`). Todos os valores são simulados, não são medições de hardware.

<p align="center">
  <img src="docs/screenshots/scenarios.png" alt="Os cenários do emissor simulado" width="90%">
  <br>
  <sub>Os cenários do emissor simulado</sub>
</p>

<p align="center">
  <img src="docs/screenshots/high-vswr-trip.png" alt="Carga aberta: o supervisor simulado reduz a potência e dispara" width="90%">
  <br>
  <sub>Carga aberta: o supervisor simulado reduz a potência e dispara</sub>
</p>

<p align="center">
  <img src="docs/screenshots/readings.png" alt="Dez leituras simuladas, as duas últimas sem sensor" width="90%">
  <br>
  <sub>Dez leituras simuladas, as duas últimas sem sensor</sub>
</p>

## 📊 Estado do projeto

| Item | Estado |
|---|---|
| Estrutura, testes e CI | 🟡 |
| Funcionalidades | 🟡 |
| Validação em hardware real | 🔴 |

🟡 iniciado, 💡 previsto, 🔴 por fazer.

## 📂 Estrutura do repositório

```text
SYNWAVE-TEST/
├── .github/
│       # Fluxos de trabalho e modelos
├── docs/
│       # Documentação e fontes das figuras
├── images/
│       # Banner, ícone e figuras
├── src/
│       # Código-fonte
├── tests/
│       # Testes
├── tools/
│       # Ferramentas e validador
├── README.md, README_deu.md, README_fra.md, README_ita.md
│   README_jpn.md, README_por.md, README_spa.md, README_zho.md
│       # Este documento em oito idiomas
├── CODE_OF_CONDUCT.md, CONTRIBUTING.md, SECURITY.md
│   SUPPORT.md
│       # Contribuição, conduta, segurança e apoio
├── .gitattributes, .gitignore
│       # Definições do Git
├── pyproject.toml
│       # Configuração de compilação
├── build-test.bat, build-test.sh, build.bat, build.sh
│   run.bat, run.sh, test.bat, test.sh
│       # Lançadores para compilar, testar e executar
├── CHANGELOG.md
│       # Histórico de alterações
├── LICENSE
│       # Texto da licença
└── synwave.project.json
        # Manifesto do projeto
```

<p align="center">
  <img src="images/repository-structure.svg" alt="Estrutura do repositório" width="100%">
</p>

## 🚀 Primeiros passos

Verifique o repositório e depois compile e teste. As compilações também correm no GitHub Actions.

```bash
python tools/synwave_ci_validate.py
python -m compileall -q tools tests
python -m unittest discover -s tests -v
```

## 🛡️ Segurança

Nada emite por omissão. Armar é distinto de configurar, a inibição de RF por hardware, independente, tem a última palavra, e um valor desatualizado ou em falta é desconhecido, nunca bom. Emitir exige licença na maioria dos países.

## 🔗 Repositórios relacionados

**SYNWAVE** é composto por repositórios independentes. Cada um tem a sua versão, os seus testes e o seu README; esta é a família completa:

* **[SYNWAVE-CORE](https://github.com/JuanenRac/SYNWAVE-CORE)** - O modelo comum do SYNWAVE: os contratos e definições em que os outros repositórios assentam.
* **[SYNWAVE-DOCS](https://github.com/JuanenRac/SYNWAVE-DOCS)** - A documentação pública do SYNWAVE e as ferramentas que desenham a marca e escrevem os README de todos os repositórios.
* **[SYNWAVE-SERVER](https://github.com/JuanenRac/SYNWAVE-SERVER)** - O servidor do SYNWAVE: o ponto único com que os clientes falam para a API, o estado e a orquestração.
* **[SYNWAVE-STUDIO](https://github.com/JuanenRac/SYNWAVE-STUDIO)** - A aplicação web para configurar e operar o SYNWAVE a partir de um computador.
* **[SYNWAVE-HMI](https://github.com/JuanenRac/SYNWAVE-HMI)** - A consola local do equipamento, num ecrã tátil ESP32-P4.
* **[SYNWAVE-ANDROID](https://github.com/JuanenRac/SYNWAVE-ANDROID)** - A aplicação Android para supervisionar e controlar o SYNWAVE a partir de um telemóvel ou tablet.
* **[SYNWAVE-IOS](https://github.com/JuanenRac/SYNWAVE-IOS)** - A aplicação para iPhone para supervisionar e controlar o SYNWAVE, uma adaptação da versão Android.
* **[SYNWAVE-WATCH-ANDROID](https://github.com/JuanenRac/SYNWAVE-WATCH-ANDROID)** - A aplicação Wear OS para alertas e um resumo breve do estado no pulso.
* **[SYNWAVE-MEDIA](https://github.com/JuanenRac/SYNWAVE-MEDIA)** - Ingestão de média: fontes, buffers, reamostragem e metadados antes da codificação.
* **[SYNWAVE-ENCODER](https://github.com/JuanenRac/SYNWAVE-ENCODER)** - Os motores de codificação do SYNWAVE, desenvolvidos pelo projeto.
* **[SYNWAVE-MUX](https://github.com/JuanenRac/SYNWAVE-MUX)** - Multiplexagem conforme a norma de difusão, para FM e DAB.
* **[SYNWAVE-BROADCAST](https://github.com/JuanenRac/SYNWAVE-BROADCAST)** - Planeamento e coordenação dos serviços no ar: perfis, continuidade e comutação em falha.
* **[SYNWAVE-CONTROL](https://github.com/JuanenRac/SYNWAVE-CONTROL)** - A fronteira entre os serviços e o hardware: abstração, controladores e supervisão.
* **[SYNWAVE-FPGA](https://github.com/JuanenRac/SYNWAVE-FPGA)** - O desenho da FPGA: a parte de tempo real do caminho do sinal e as suas proteções em hardware.
* **[SYNWAVE-RF](https://github.com/JuanenRac/SYNWAVE-RF)** - Controlo de RF: perfis, permissão para emitir, dados de calibração e telemetria.
* **[SYNWAVE-RF-ANALYZER](https://github.com/JuanenRac/SYNWAVE-RF-ANALYZER)** - Aquisição e medição sobre uma amostra acoplada do sinal de saída.
* **[SYNWAVE-HARDWARE](https://github.com/JuanenRac/SYNWAVE-HARDWARE)** - Os ficheiros de desenho da placa de suporte: conversores, relógios, RF de baixo nível e encravamento.
* **[SYNWAVE-PA](https://github.com/JuanenRac/SYNWAVE-PA)** - O desenho de andares de potência FM e DAB separados, com filtros e arrefecimento.
* **[SYNWAVE-POWER](https://github.com/JuanenRac/SYNWAVE-POWER)** - O desenho das fontes, da distribuição em corrente contínua, das proteções e da ordem de arranque.
* **[SYNWAVE-FIRMWARE](https://github.com/JuanenRac/SYNWAVE-FIRMWARE)** - O firmware dos controladores dos módulos: andares de potência, fontes e supervisor auxiliar.
* **[SYNWAVE-OS](https://github.com/JuanenRac/SYNWAVE-OS)** - A imagem Linux do módulo de computação, com serviços, atualização e recuperação.
* **[SYNWAVE-INFRA](https://github.com/JuanenRac/SYNWAVE-INFRA)** - Entrega: empacotamento, assinatura, listas de componentes, instalação e reversão.
* **[SYNWAVE-TOOLS](https://github.com/JuanenRac/SYNWAVE-TOOLS)** - Ferramentas de desenvolvimento: validadores, diagnóstico, análise de registos e apoios de laboratório.
* **SYNWAVE-TEST** (este repositório) - Simuladores, vetores de conformidade e bancadas de ensaio para todo o ecossistema.
* **[SYNWAVE-SDK](https://github.com/JuanenRac/SYNWAVE-SDK)** - Bibliotecas cliente para programas que usam a API pública do SYNWAVE.
* **[SYNWAVE-UPDATER](https://github.com/JuanenRac/SYNWAVE-UPDATER)** - Encontra, instala e atualiza os repositórios SYNWAVE num computador, um projeto de cada vez, na linha de comandos ou numa janela em oito idiomas.

## 👤 Autor

**JuanenRac (Electro Hobby 3D)** · electrohobby3d@gmail.com

## 📄 Licença

Consulte [LICENSE](LICENSE) (GPL-3.0-or-later).
