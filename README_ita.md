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
  <b>Italiano</b> |
  <a href="README_jpn.md">日本語</a> |
  <a href="README_zho.md">简体中文</a> |
  <a href="README_por.md">Português</a>
</p>

**Simulatori, vettori di conformità e banchi di prova per tutto l'ecosistema.**

<p align="center">
  <img src="https://img.shields.io/badge/License-GPL%203.0--or--later-D90429.svg" alt="GPL-3.0-or-later">
  <img src="https://img.shields.io/badge/Language-Python-5E656E.svg" alt="Language: Python">
  <img src="https://img.shields.io/badge/Version-0.0.6-D90429.svg" alt="Version: 0.0.6">
  <img src="https://img.shields.io/badge/Maturity-scaffolding-0B0B0D.svg" alt="Maturity: scaffolding">
</p>

---

**Stato reale:** Questo repository è in una fase iniziale. È implementato solo quanto elencato sotto e nulla è stato eseguito su hardware SYNWAVE reale.

---

## 📋 In breve

| | |
|---|---|
| Versione | `0.0.6` |
| Maturità | Fase iniziale |
| Tecnologie | Python 3.11+ |
| Destinazione | Postazione di sviluppo e CI |
| Licenza | GPL-3.0-or-later |
| Test | 271 (`unittest`) |

## 📡 Che cos'è

Simulatori, vettori di conformità e banchi di prova per tutto l'ecosistema.

SYNWAVE è un progetto di trasmettitore ed eccitatore digitale FM (87-108 MHz) e DAB (174-230 MHz) con uscita RF a basso livello per amplificatori esterni. Sono obiettivi di progetto, non valori misurati.

## 🧩 Architettura

<p align="center">
  <img src="images/architecture.svg" alt="Architettura" width="100%">
</p>

Sostituisce l'hardware che non esiste ancora. Una simulazione non vale mai come prova del comportamento RF.

### Accanto ai programmi della comunità

La catena DAB di SYNWAVE viene eseguita accanto a ODR-DabMux, ODR-DabMod, etisnoop, dablin, welle.io, dab2eti ed eti-cmdline sugli stessi dati simulati, funzione per funzione: [COMMUNITY.md](https://github.com/JuanenRac/SYNWAVE-TEST/blob/main/docs/COMMUNITY.md). L'esecuzione è ripetibile perché le versioni sono fissate: i commit di SYNWAVE in [pins.json](https://github.com/JuanenRac/SYNWAVE-TEST/blob/main/tools/community/pins.json), quelli di etisnoop e ODR-AudioEnc in [setup.sh](https://github.com/JuanenRac/SYNWAVE-TEST/blob/main/tools/community/setup.sh), quelli di dab2eti ed eti-cmdline in [build_others.sh](https://github.com/JuanenRac/SYNWAVE-RF-ANALYZER/blob/main/tests/chain/build_others.sh); gli altri programmi della comunità sono i pacchetti di Ubuntu 24.04, elencati in fondo alla pagina.

La pagina misura il tempo di processore, non la memoria. Il dato sulla memoria viene da una prova separata su un Raspberry Pi CM5: con dieci stazioni il servizio delle stazioni ha usato circa 1,5 GB di memoria e due dei quattro core.

## 🔧 Cosa c'è oggi

Un simulatore con seme della telemetria di un modulo di potenza, con guasti, e un modello di trasmettitore con tre stadi di potenza, collegamento di silenziamento, battito, interblocco e sensore di temperatura, con latenze e guasti iniettati secondo un calendario. Un contratto (versione 1) che esprime osservazioni e comandi come dati semplici, validati su entrambi i lati, e un controllore di riferimento che lo rispetta, così gli scenari di integrazione non richiedono nessun altro repository (nel processo o tramite una pipe). Un banco di prova con un trasmettitore simulato: una macchina a stati con supervisore percorsa da otto scenari, tra cui l'inibizione RF hardware che prevale su qualsiasi comando, la perdita di telemetria, un ROS alto con riduzione di potenza e un carico aperto che provoca un guasto. Un verificatore di sicurezza fa passare ogni scenario su molti semi, e una riga di comando li elenca ed esegue. I parametri sono in file di configurazione letti in modo rigoroso. Nulla trasmette e i numeri sono illustrativi. Con test. Ha inoltre un intero apparato simulato con scenari di guasto (ingressi audio, multiplex DAB, RDS, catena del trasmettitore, protezioni di amplificatore e alimentazione, riferimento di tempo), che si può servire su questo computer con le rotte HTTP e i topic MQTT dei contratti del server e confrontare da un capo all'altro con SYNWAVE-SERVER, e prove di accettazione a scatola nera del server. Nessuna rotta arma o trasmette.

## 📸 Schermate

Output reale dei comandi mostrati, disegnato come immagine da `tools/screenshots.py` (workflow `Screenshots`). Tutti i valori sono simulati, non misure su hardware.

<p align="center">
  <img src="docs/screenshots/scenarios.png" alt="Gli scenari del trasmettitore simulato" width="90%">
  <br>
  <sub>Gli scenari del trasmettitore simulato</sub>
</p>

<p align="center">
  <img src="docs/screenshots/high-vswr-trip.png" alt="Carico aperto: il supervisore simulato riduce la potenza e interviene" width="90%">
  <br>
  <sub>Carico aperto: il supervisore simulato riduce la potenza e interviene</sub>
</p>

<p align="center">
  <img src="docs/screenshots/readings.png" alt="Dieci letture simulate, le ultime due senza sensore" width="90%">
  <br>
  <sub>Dieci letture simulate, le ultime due senza sensore</sub>
</p>

## 📊 Stato del progetto

| Voce | Stato |
|---|---|
| Struttura, test e CI | 🟡 |
| Funzioni | 🟡 |
| Validazione su hardware reale | 🔴 |

🟡 avviato, 💡 previsto, 🔴 non fatto.

## 📂 Struttura del repository

```text
SYNWAVE-TEST/
├── .github/
│       # Flussi di lavoro e modelli
├── docs/
│       # Documentazione e sorgenti delle figure
├── images/
│       # Banner, icona e figure
├── src/
│       # Codice sorgente
├── tests/
│       # Test
├── tools/
│       # Strumenti e validatore
├── README.md, README_deu.md, README_fra.md, README_ita.md
│   README_jpn.md, README_por.md, README_spa.md, README_zho.md
│       # Questo documento in otto lingue
├── CODE_OF_CONDUCT.md, CONTRIBUTING.md, SECURITY.md
│   SUPPORT.md
│       # Contributi, condotta, sicurezza e supporto
├── .gitattributes, .gitignore
│       # Impostazioni Git
├── pyproject.toml
│       # Configurazione di build
├── build-test.bat, build-test.sh, build.bat, build.sh
│   run.bat, run.sh, test.bat, test.sh
│       # Avviatori per compilare, provare ed eseguire
├── CHANGELOG.md
│       # Cronologia delle modifiche
├── LICENSE
│       # Testo della licenza
└── synwave.project.json
        # Manifesto del progetto
```

<p align="center">
  <img src="images/repository-structure.svg" alt="Struttura del repository" width="100%">
</p>

## 🚀 Primi passi

Controllate il repository, poi compilate e provate. Le compilazioni vengono eseguite anche su GitHub Actions.

```bash
python tools/synwave_ci_validate.py
python -m compileall -q tools tests
python -m unittest discover -s tests -v
```

## 🛡️ Sicurezza

Nulla trasmette per impostazione predefinita. Armare è distinto dal configurare, l'inibizione RF hardware indipendente ha l'ultima parola e un dato scaduto o mancante è sconosciuto, mai valido. Trasmettere richiede una licenza nella maggior parte dei paesi.

## 🔗 Repository collegati

**SYNWAVE** è formato da repository indipendenti. Ognuno ha la sua versione, i suoi test e il suo README; questa è l'intera famiglia:

* **[SYNWAVE-CORE](https://github.com/JuanenRac/SYNWAVE-CORE)** - Il modello comune di SYNWAVE: i contratti e le definizioni su cui si basano gli altri repository.
* **[SYNWAVE-DOCS](https://github.com/JuanenRac/SYNWAVE-DOCS)** - La documentazione pubblica di SYNWAVE e gli strumenti che disegnano il marchio e scrivono i README di tutti i repository.
* **[SYNWAVE-SERVER](https://github.com/JuanenRac/SYNWAVE-SERVER)** - Il server di SYNWAVE: il punto unico con cui parlano i client per API, stato e orchestrazione.
* **[SYNWAVE-STUDIO](https://github.com/JuanenRac/SYNWAVE-STUDIO)** - L'applicazione web per configurare e usare SYNWAVE da un computer.
* **[SYNWAVE-HMI](https://github.com/JuanenRac/SYNWAVE-HMI)** - La console locale dell'apparato, su un display touch ESP32-P4.
* **[SYNWAVE-ANDROID](https://github.com/JuanenRac/SYNWAVE-ANDROID)** - L'app Android per supervisionare e controllare SYNWAVE da telefono o tablet.
* **[SYNWAVE-IOS](https://github.com/JuanenRac/SYNWAVE-IOS)** - L'app per iPhone per supervisionare e controllare SYNWAVE, adattamento di quella Android.
* **[SYNWAVE-WATCH-ANDROID](https://github.com/JuanenRac/SYNWAVE-WATCH-ANDROID)** - L'app Wear OS per avvisi e un breve riepilogo dello stato al polso.
* **[SYNWAVE-MEDIA](https://github.com/JuanenRac/SYNWAVE-MEDIA)** - Acquisizione dei contenuti: sorgenti, buffer, ricampionamento e metadati prima della codifica.
* **[SYNWAVE-ENCODER](https://github.com/JuanenRac/SYNWAVE-ENCODER)** - I motori di codifica di SYNWAVE, sviluppati dal progetto.
* **[SYNWAVE-MUX](https://github.com/JuanenRac/SYNWAVE-MUX)** - Multiplazione secondo lo standard di diffusione, per FM e DAB.
* **[SYNWAVE-BROADCAST](https://github.com/JuanenRac/SYNWAVE-BROADCAST)** - Pianificazione e coordinamento dei servizi in onda: profili, continuità e failover.
* **[SYNWAVE-CONTROL](https://github.com/JuanenRac/SYNWAVE-CONTROL)** - Il confine tra i servizi e l'hardware: astrazione, driver e supervisione.
* **[SYNWAVE-FPGA](https://github.com/JuanenRac/SYNWAVE-FPGA)** - Il progetto FPGA: la parte in tempo reale del percorso del segnale e le sue protezioni hardware.
* **[SYNWAVE-RF](https://github.com/JuanenRac/SYNWAVE-RF)** - Controllo RF: profili, permesso di trasmissione, dati di calibrazione e telemetria.
* **[SYNWAVE-RF-ANALYZER](https://github.com/JuanenRac/SYNWAVE-RF-ANALYZER)** - Acquisizione e misura su un campione accoppiato del segnale in uscita.
* **[SYNWAVE-HARDWARE](https://github.com/JuanenRac/SYNWAVE-HARDWARE)** - I file di progetto della scheda carrier: convertitori, clock, RF a basso livello e interblocco.
* **[SYNWAVE-PA](https://github.com/JuanenRac/SYNWAVE-PA)** - Il progetto di stadi di potenza FM e DAB separati, con filtri e raffreddamento.
* **[SYNWAVE-POWER](https://github.com/JuanenRac/SYNWAVE-POWER)** - Il progetto di alimentatori, distribuzione in continua, protezioni e sequenza di accensione.
* **[SYNWAVE-FIRMWARE](https://github.com/JuanenRac/SYNWAVE-FIRMWARE)** - Il firmware dei controllori nei moduli: stadi di potenza, alimentatori e supervisore ausiliario.
* **[SYNWAVE-OS](https://github.com/JuanenRac/SYNWAVE-OS)** - L'immagine Linux del modulo di calcolo, con servizi, aggiornamenti e ripristino.
* **[SYNWAVE-INFRA](https://github.com/JuanenRac/SYNWAVE-INFRA)** - Distribuzione: pacchetti, firma, elenchi dei componenti, installazione e ripristino.
* **[SYNWAVE-TOOLS](https://github.com/JuanenRac/SYNWAVE-TOOLS)** - Strumenti di sviluppo: validatori, diagnostica, analisi dei log e ausili da laboratorio.
* **SYNWAVE-TEST** (questo repository) - Simulatori, vettori di conformità e banchi di prova per tutto l'ecosistema.
* **[SYNWAVE-SDK](https://github.com/JuanenRac/SYNWAVE-SDK)** - Librerie client per i programmi che usano l'API pubblica di SYNWAVE.
* **[SYNWAVE-UPDATER](https://github.com/JuanenRac/SYNWAVE-UPDATER)** - Trova, installa e aggiorna i repository SYNWAVE su un computer, un progetto alla volta, da riga di comando o da una finestra in otto lingue.

## 👤 Autore

**JuanenRac (Electro Hobby 3D)** · electrohobby3d@gmail.com

## 📄 Licenza

Vedi [LICENSE](LICENSE) (GPL-3.0-or-later).
