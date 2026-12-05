# Revisione architetturale di llm-dev

Data: 5 dicembre 2026  
Baseline: `87ffe58e87e7e2911075089afd7dd3c31cae1446`  
Metodo: ispezione statica di codice, configurazione, documentazione e risultati esistenti. Nessun test, modello o download avviato. I riferimenti di riga si riferiscono alla baseline indicata.

## Valutazione

Il repository è una buona base per eseguire worker locali attraverso harness intercambiabili. La pulizia di factory, dashboard, bootstrap e vecchie card ha ridotto la complessità. I moduli esistenti consentono un'evoluzione incrementale: non emerge la necessità di una riscrittura o di separare subito il laboratorio in un altro repository.

Il sistema attuale è un toolkit guidato da un supervisor esterno. Pianificazione, review ed escalation dipendono dalla sessione Codex/Claude o dall'operatore; non sono un ciclo persistente implementato nel prodotto. Questa scelta è coerente con l'uso attuale, ma resta una distanza dall'obiettivo di un orchestratore completo.

Le priorità immediate sono l'affidabilità degli esiti, la comparabilità delle misure e la generalizzazione degli script.

## Copertura dell'obiettivo

| Componente | Implementazione verificata | Limite |
|---|---|---|
| Supervisor Codex/Claude Code | Procedura in `SUPERVISOR.md` e `WORKSHOP.md` | Nessun adapter o stato persistente richiesta/tentativi/review/consegna |
| Supervisor via API frontier | Assente dal flusso esaminato | Integrazione da progettare quando richiesta |
| Aider/OpenCode/Qwen Code | Comandi ed esecuzione in `llmdev/runner.py:64`, `:175`, `:277` | Metriche ed errori non normalizzati fra harness |
| Ollama/llama.cpp/MLX/Splash | Registro e avvio in `llmdev/registry.py:6`, `llmdev/server.py:13` | Capacità di gestione e download disallineate |
| LM Studio | Assente dal registro | Manca anche una modalità esplicita per server esterni già avviati |
| Catalogo e download | TOML, ruoli, download Ollama/Hugging Face | Nessuna revisione dei pesi fissata nel modello dati; supporto incompleto Splash e GGUF suddivisi |
| Qualità | Card, controlli, eval con test nascosti | Esiti da distinguere; isolamento limitato |
| Latenza | TTFT, decode, sweep, studi ripetibili in parte | Fallback token impreciso e manifest incompleto |
| Memoria e costi | Campionamento di sistema, stima fit, conteggio Claude/Aider | Mancano picchi per run e costo completo fino alla patch approvata |

## Rilievi prioritari

### R1 — P1: il significato di passed è incompleto

Evidenza: `llmdev/runner.py:344` calcola il successo dei controlli; `:392` registra il codice d'uscita dell'harness, ma `:394` non lo considera e non considera `llm_errors`. `llmdev/cards.py:68` accetta una lista vuota di controlli, per cui `all([])` risulta vero.

Impatto: un harness terminato con errore può lasciare file che superano i controlli e produrre una run verde. Il verde non dimostra che il lavoro richiesto sia stato completato o approvato.

Intervento: separare esito del processo, controlli, qualità e approvazione; definire esplicitamente la politica per harness non riuscito e controlli assenti. Non equiparare automaticamente tutti gli errori transitori del log a un fallimento definitivo.

Accettazione: casi con harness non-zero, controlli vuoti, timeout e controlli superati restituiscono stati distinti e documentati.

### R2 — P1: il controllo delle modifiche ha punti ciechi

Evidenza: `llmdev/runner.py:317-344` confronta insiemi di percorsi prima/dopo e calcola i file estranei prima dei controlli.

Impatto: una modifica aggiuntiva a un file già sporco fuori da `edit` non viene rilevata; le modifiche prodotte dai controlli successivi non sono incluse nel controllo finale. Il runner non impone un workspace pulito.

Intervento: usare workspace dedicati e puliti, oppure confrontare contenuti e stato iniziale; ricontrollare dopo tutte le fasi. Definire il trattamento di file ignorati, modifiche staged e percorsi esterni.

Accettazione: rilevare sia il cambiamento a un file già sporco fuori da `edit`, sia un file estraneo scritto durante un controllo.

### R3 — P1: usage degli agenti rappresentato come zero

Evidenza: `llmdev/evals.py:61-67` e `llmdev/metrics.py:56-61` cercano soltanto `aider.md` e inizializzano i contatori a zero. Il runner salva invece OpenCode/Qwen in `agent.log`. Il problema è presente anche nei risultati già salvati.

Impatto: i token di Aider e degli agenti non sono confrontabili. Zero confonde assenza di misura e consumo nullo.

Intervento: estrarre usage per ciascun harness, mantenendo log grezzi e provenienza della misura; usare `null` quando il dato non è disponibile. Collegare i consumi del supervisor alla richiesta e ai suoi tentativi.

Accettazione: ogni harness restituisce usage misurato oppure esplicitamente non disponibile; nessun costo viene dedotto da uno zero fittizio.

### R4 — P1: identità e riproducibilità delle run incomplete

Evidenza: `llmdev/runner.py:290-293` identifica una run con secondo e ID card, riutilizzando una directory esistente. `:380-405` non conserva un manifest completo della configurazione e delle versioni.

Impatto: possibili collisioni fra run della stessa card; modifiche successive a modelli, strumenti e card rendono difficile riprodurre i risultati.

Intervento: ID univoco, versione dello schema, scritture atomiche e manifest con revisione del codice, stato iniziale, hash della card, modello/configurazione risolti, versioni degli strumenti e condizioni della macchina. JSON/JSONL restano sufficienti per la scala attuale.

Accettazione: due run simultanee della stessa card rimangono separate; ogni risultato rimanda a input e configurazione conservati.

### R5 — P2: Workshop e Lab ancora legati a StudioPilot

Evidenza: `bin/batch:14-15` contiene percorsi predefiniti StudioPilot; `:44-45` copia le card nel progetto; `:50-51` cerca l'ultima directory della card; `:64` impone una suite Python specifica. `bin/study:35-61` incorpora progetto, card e commit; `:188` condivide la virtualenv tramite symlink.

Impatto: il toolkit non è ancora riutilizzabile senza adattamenti e gli ambienti degli studi non sono indipendenti.

Intervento: richiedere progetto e sorgente delle card, mantenere le card fuori dal progetto, configurare i controlli e leggere l'identificativo esatto della run. Spostare il dataset dello studio in un manifest esterno; dichiarare e fissare l'ambiente di esecuzione.

Accettazione: eseguire lo stesso flusso su un secondo progetto con una suite diversa senza cambiare gli script.

## Adapter, configurazione e dipendenze

- La separazione fra `cards`, `registry`, `server`, `runner`, `bench`, `evals` e `metrics` è appropriata. Le funzioni sostituibili per processi, HTTP e clock facilitano i test.
- Gli adapter sono rami condizionali: sufficiente per ora. Conviene introdurre contratti piccoli per capacità comuni, evitando un framework di plugin prematuro.
- Splash è avviabile, ma `llmdev/cli.py:278` e `llmdev/pull.py:35-50` non lo supportano per registrazione/download. Anche `fit` supporta soltanto MLX e llama.
- `llmdev/server.py:31-38` non trasmette `ctx` al server MLX; la capacità configurata non equivale a un limite applicato.
- `llmdev/server.py:69-75` verifica HTTP 200 da `/models`, senza confermare il modello effettivamente servito.
- `llmdev/pull.py:45-48` scarica il singolo file GGUF configurato; non risolve automaticamente gli altri shard o un draft associato.
- Il codice Python esaminato usa la libreria standard. Gli strumenti esterni restano dipendenze essenziali, senza un manifest comune che ne fissi le versioni. Il launcher `bin/llm:5-8` usa direttamente il checkout.
- Configurazione e dati sono ancorati al repository in `llmdev/cli.py:9-15`. Percorsi configurabili e separazione fra catalogo, profilo di runtime e impostazioni della macchina migliorerebbero la portabilità.

## Benchmark e isolamento

Qualità: `llmdev/evals.py:19-45` crea un repository temporaneo e introduce i test nascosti dopo il worker. È una buona separazione operativa; non impedisce all'agente di accedere ad altre parti della macchina. Qwen usa modalità `yolo` (`llmdev/runner.py:67-69`) e il processo eredita l'ambiente (`:313-315`). I timeout dei processi principali non costituiscono una politica completa di cancellazione dei discendenti.

Latenza: `llmdev/bench.py:64-65` usa il numero di eventi streaming quando manca usage. Gli eventi non equivalgono necessariamente ai token: segnare la misura come stimata o indisponibile. `llmdev/lab.py:36-38` usa la prima TTFT come `load_s`, che può includere costi diversi dal caricamento e non garantisce un avvio a freddo.

Memoria: `llmdev/system.py:65` campiona dati della macchina, ma runner e benchmark non ne conservano un picco per esecuzione. `llmdev/fit.py:47-54` usa dimensione dei pesi e fattore 1,15: è una stima preliminare, non una misura del consumo con KV cache, contesto e draft.

Costi: `bin/tokens` legge transcript Claude e log Aider. Manca una misura uniforme del lavoro completo: pianificazione, tentativi locali, correzioni, review e consegna approvata. Non sono presenti tariffe versionate o un costo monetario completo per richiesta.

Test del toolkit: i test esaminati usano in larga parte fakes e directory temporanee. Alcuni test avviano realmente una shell (`tests/test_runner.py:352-364`), in contrasto con il divieto generale di `AGENTS.md:17`: distinguerli come test di integrazione. La suite non è stata eseguita durante questa revisione e non se ne attesta il superamento.

## Coerenza documentale dopo la pulizia

`AGENTS.md:9`, `:19` e `:25` continuano a prescrivere `cards/` e `cards/QUESTIONS.md`, mentre `SUPERVISOR.md:23` colloca le nuove card in `work/<project>/`. Allineare posizione delle card e canale per le domande: le istruzioni obsolete possono indurre i worker a creare file non previsti.

TUI e pulizia del catalogo sono esplicitamente rinviate dopo E15 (`CONTEXT.md:67`). Trattarle come attività pianificate, senza confonderle con regressioni introdotte dalla revisione.

## Sequenza raccomandata

1. Correggere R1 e R2; rendere univoche le run e affidabile la cancellazione dei processi.
2. Uniformare usage, manifest e memoria per run; distinguere dati misurati, stimati e assenti.
3. Generalizzare batch e study e allineare AGENTS.md al nuovo flusso delle card.
4. Completare capacità dei backend e supporto a server esterni/LM Studio.
5. Aggiungere stato persistente richiesta/tentativi/review/consegna quando serve continuità fra sessioni; introdurre adapter supervisor/API frontier su quel contratto.

Il criterio di successo deve essere il tempo e il costo fino a una patch approvata, accompagnati da qualità verificata. Velocità del modello e verde dei controlli sono misure parziali.
