# Revisione completa e ristrutturazione di llm-dev

5 dicembre 2026. Questa revisione sostituisce la precedente valutazione architetturale.
Baseline analizzata: e150524, con le modifiche concorrenti identificate e ricontrollate.
Le evidenze sulla versione precedente sono conservate nel laboratorio, sotto
legacy/llm-dev-before-split, con gli stessi percorsi e numeri di riga.
La ristrutturazione successiva è descritta separatamente: un rilievo storico non viene
presentato come difetto ancora presente nel nuovo motore.

## Obiettivo adottato

Un tool locale per sviluppare software, invocabile da Claude, Codex o altri supervisor attraverso
un contratto stabile. Il supervisor affida obiettivi e accettazione; il worker locale legge il
progetto, sceglie la soluzione e scrive codice e test. Nessuna soluzione dettata, nessun obbligo
per il caller di conoscere modelli, harness, runtime o dataset.

Una configurazione predefinita completa. Un laboratorio esterno scopre e valuta novità con prove
brevi e pertinenti, poi propone aggiornamenti reversibili. Lavorare su software resta la funzione
del prodotto; il laboratorio non deve diventare il suo contenuto o condizionarne il comportamento.

## Metodo e copertura

- Inventario dei 65 file tracciati della baseline; lettura dei moduli del motore, cinque script,
  istruzioni, configurazione, specifiche e validatori degli eval, registro e criteri di promozione.
- Lettura delle istruzioni globali di Claude, delle istruzioni del task settimanale, delle
  integrazioni song-video e StudioPilot e delle memorie indicizzate pertinenti.
- Esecuzione della suite precedente su copia: 266 test superati. Rete, kill e processi inattesi
  bloccati nella suite; le due brevi prove shell previste sono state ammesse.
- Riproduzioni isolate su repository temporanei: errori Git, patch staged, score nascosti,
  instradamento harness e consumo mancante. Nessun progetto utente usato come benchmark.
- Lettura dei record salvati: 160 eval e 99 benchmark, nessuna riga JSON non valida.
  Tutti i 23 record OpenCode e i 16 Qwen esaminati riportavano zero token.
- Verifica dello schema dei contatori su tre transcript Codex e delle duplicazioni usage su
  tre transcript Claude, senza esportarne il contenuto. Nessuna riconciliazione con fatturazione.
- Nessuna verifica esaustiva di ogni file personale, di ogni chat storica o di ogni automazione
  remota. L'ispezione del file del task settimanale non prova che il timer nell'app sia attivo.
- Le prestazioni pubblicate dai fornitori non sono state assunte come misure locali.

## Criteri logici

| Criterio | Domanda |
|---|---|
| Utilità | Il lavoro consegnato giustifica preparazione e supervisione? |
| Autonomia | Il worker risolve il compito o trascrive la soluzione? |
| Incapsulamento | Il caller usa un contratto o deve esplorare il repository? |
| Indipendenza | Il prodotto può funzionare senza laboratorio e progetti specifici? |
| Correttezza | Il risultato rappresenta ciò che è stato realmente verificato? |
| Misurabilità | Ogni numero ha fonte, unità, copertura e confine? |
| Riproducibilità | Input, configurazione, revisione e risultati sono conservati? |
| Controllo | Fallimenti, arresto, modifiche e adozioni hanno confini espliciti? |
| Evoluzione | Gli aggiornamenti migliorano il prodotto senza cambiare il contratto? |

## Rilievi sulla versione precedente

P1 indica un problema che può alterare consegna, decisioni o misure principali.
P2 indica una limitazione operativa o di robustezza da gestire senza confonderla con un risultato.

| ID | Priorità | Evidenza e conseguenza | Criterio di chiusura |
|---|---|---|---|
| A1 | P1 | Il supervisor costruisce card con edit/read/checks e scelte interne; non esiste un ingresso per un obiettivo di prodotto. WORKSHOP.md:24 e runner.py:58. | Un caller invoca un obiettivo senza progettare l'implementazione o scegliere il modello. |
| A2 | P1 | La memoria indicizzata qwen-supervision.md prescrive ancora codice esatto dopo due incomprensioni e dà per economica la delega. La guida corretta non elimina quella fonte. | Le istruzioni attive rimandano al contratto corrente; i worker non ereditano le memorie del supervisor. |
| A3 | P1 | docs/ROUTING.md:35 prescrive ancora le dieci card ritirate, 9/10 e velocità. Il task settimanale richiama quel percorso e può promuovere autonomamente. | Dataset espliciti, requisiti autonomi, nessuna promozione per copia o da policy obsolete. |
| A4 | P1 | E16 esclude specifiche e review finale nella sessione principale; confronta due compiti diversi. EXPERIMENTS.md:63. | Copertura completa dichiarata, costi comuni espliciti, più compiti comparabili; risparmio non dimostrato quando mancano dati. |
| A5 | P1 | I ruoli selezionano solo il modello; harness scelto altrove. ROLE=agent non fa scegliere un harness agente a batch. registry.py:121, bin/batch:51, cli.py:273. | Un profilo include modello, runtime, harness e limiti; un solo default per l'uso ordinario. |
| A6 | P1 | study.run_eval non passa HARNESS e ignora l'esito complessivo dei test nascosti. bin/study:256-267. Riprodotto passed=true con hidden 0/89. | Lo studio usa lo stesso percorso pubblico, registra il profilo esatto e valida indipendentemente. |
| A7 | P1 | summary elimina tutte le ripetizioni dopo la prima prima di calcolare i totali. bin/study:282-309. Se un'eccezione precede la scrittura, manca anche la riga. | Tutti i tentativi e le ripetizioni compaiono, inclusi fallimenti e non eseguiti. |
| A8 | P1 | evals e metrics cercano solo aider.md, inizializzando gli altri usage a zero. evals.py:61-67, metrics.py:56-61. | Record strutturati per harness, contatori osservati e completezza distinti; null per dati assenti. |
| A9 | P1 | Patch estratta con git diff senza baseline/cached: una modifica staged produce run verde e patch vuota. runner.py:398-411. Riprodotto con Git reale temporaneo. | Patch binaria contro il commit iniziale, includendo staged e nuovi file; commit inattesi segnalati. |
| A10 | P1 | status_codes ignora errori Git: un returncode 128 con stdout vuoto diventa repository pulito. runner.py:264-279. | Ogni errore Git interrompe esplicitamente il percorso. |
| A11 | P1 | batch modifica i file dopo i checks per annullare la pulizia whitespace e poi committa senza ricontrollare quella versione. bin/batch:60-79. Sul rosso ripristina tutto il tree; errori commit non governano il messaggio finale. | Verificare la stessa patch consegnata; nessun reset del progetto o commit automatico. |
| A12 | P1 | Checks compilabili ma senza contenuto utile possono passare: checks=[""] accettato. ID e percorsi non delimitati dal parser. cards.py:53-88. | Contratto validato, comandi non vuoti, workspace e percorsi autorizzati espliciti. |
| A13 | P1 | Meta non conserva un manifest completo di richiesta e profilo; directory interrotta senza meta scompare dalla lettura delle run. runner.py:439-466, metrics.py:49. | Stato persistente dal submit, snapshot immutabili, hash, eventi, tentativi e interruzioni visibili. |
| A14 | P2 | health considera sufficiente HTTP 200 da models, senza identità; stop usa solo PID e non attende uscita. server.py:69-75,147-169. | Verifica del modello richiesto; proprietà del processo e stop atteso del gruppo avviato dal task. |
| A15 | P2 | Il lock GPU è aggirabile dai comandi diretti e può restare ambiguo senza info. bin/gpu:15-40, cli.py:28-95. | Lock OS condiviso nel percorso di esecuzione effettivo, rilasciato alla morte del processo. |
| A16 | P2 | Timeout dei genitori non garantisce stop dei discendenti; cleanup di batch/study non protetto da finally. runner.py:367-385 e bin/study:319-357. | Gruppi di processi, annullamento cooperativo e cleanup anche su errore. |
| A17 | P2 | hidden_score ricava l'esito dal testo, non dal risultato strutturato, e conta skipped come passati. evals.py:174-183. Riprodotto 10/10 con dieci skipped. | Validazione indipendente con codice d'uscita e criteri espliciti; non promuovere da un rapporto testuale ambiguo. |
| A18 | P2 | I test nascosti entrano dopo il worker, ma nello stesso ambiente utente; i worktree condividono la virtualenv. evals.py:19-55, bin/study:179. | Separare validator e worker; esplicitare il livello d'isolamento senza chiamarlo sandbox. |
| A19 | P2 | Fallback streaming usa eventi come token; load_s è prima TTFT, non caricamento misurato. bench.py:64-81, lab.py:36-38. | Metriche native quando disponibili, con unità e provenienza; nessuna stima rinominata come misura. |
| A20 | P2 | Memoria macchina campionata in TUI, non picco del task; fit usa pesi ×1,15 senza KV/draft. system.py:65, fit.py:47. | Distinguere RSS, GPU e stime; segnare i picchi non misurati come indisponibili. |
| A21 | P2 | Splash servibile ma non scaricabile dal tool; download GGUF prende solo uno shard; revisioni non fissate. pull.py:35-50, fit.py:20. | Manutenzione nel lab, revisioni immutabili, tutti gli shard e nessun download implicito in produzione. |
| A22 | P2 | Directory, risultati e tool esterni legati al checkout; mancano versione/doctor e confine installato. cli.py:9-15, bin/llm:5. | Comando installato indipendente dal checkout, configurazione macchina e prerequisiti ispezionabili. |
| A23 | P2 | Dichiarazione “nessun codice online” troppo ampia con supervisor cloud che legge codice; i processi ereditano ambiente e config. CONTEXT.md:10, runner.py:363. | Ambiente del worker selezionato e descrizione precisa dei confini; nessuna promessa di isolamento assoluto. |
| A24 | P2 | Tutti i test di modulo possono passare mentre gli script di orchestrazione sbagliano; mancano prove del contratto pubblico. | Test di submit/wait/review/apply e client lab→engine, con processi fixture brevi. |

### Cosa era già stato corretto

Il rifiuto di checks vuoti, outcome distinti, harness_returncode, directory univoche, controllo
dei file dopo i checks e digest degli untracked preesistenti erano implementati e coperti.
Il commit e150524 aveva rimosso default e commit StudioPilot dagli script e riscritto guida ed
esempio. Non vengono rimessi fra i difetti aperti. Rimanevano incoerenze in promozioni,
istruzioni esterne, script e misure: era questo il mancato controllo di chiusura della review.

## Decisione architetturale

Due repository: llm-dev (fabbrica) e llm-dev-lab (laboratorio).
Dipendenza unidirezionale lab → contratto pubblico. Il prodotto non importa benchmark o
conclusioni sperimentali. Un profilo completo predefinito; niente selezione esterna per video,
coding o ragionamento. Gli override sono un percorso esplicito di manutenzione e laboratorio.

Il caller ordinario usa il comando installato e il contratto JSON. Non legge il checkout,
le memorie dei modelli, le note degli esperimenti o il catalogo per decidere come chiamarlo.
Il sorgente resta ispezionabile dal proprietario, ma non è una dipendenza del protocollo.

## Implementazione della prima nuova versione

- Goal/acceptance e verifiche configurabili una volta per progetto.
- Task persistenti, sync/background, progressi ed eventuali domande.
- Clone indipendente del commit iniziale; sorgente sporco rifiutato, nessun reset del progetto.
- Worker con HOME/config puliti e senza credenziali cloud ereditate.
- OpenCode, Qwen Code, Aider; runtime Splash, MLX, llama.cpp, Ollama e endpoint locale esterno.
- Snapshot di richiesta/profilo, hash, tentativi e log; patch contro la baseline anche con staged.
- Checks, approvazione e applicazione distinti; nessun commit automatico.
- Gruppi di processo e cancellazione; lock OS condiviso.
- Profilo adottabile esplicitamente e rollback.
- Lab indipendente con scout, ciclo settimanale limitato, tre task nuovi non dettati,
  validatori separati, lettori Claude/Codex e pianificazione download esplicita.
- Legacy e prove precedenti conservati fuori dal percorso attivo della fabbrica.
- Pacchetto eseguibile installabile con configurazione separata: la CLI non dipende dal checkout.

### Verifica reale

Una prova nuova su un task di deduplicazione ordinata con valori non hashabili:
nessun codice della soluzione nel requisito; worker OpenCode/Qwen4 Unsloth/Splash.
Il worker ha scelto l'algoritmo, scritto l'implementazione e sette test. Il validatore indipendente
ha verificato i casi di accettazione. Circa 47,7 s complessivi, 35,3 s worker e checks.
Diff letto: soluzione coerente con i requisiti, nessuna modifica al repository sorgente.

Il log del server riporta nove richieste; il log dell'harness contiene otto record usage di step.
Questo dimostra perché parsing e copertura non sono la stessa cosa. I contatori riconosciuti
sono osservazioni parziali, non un totale completo inventato. Il parser nuovo li distingue.
Le velocità native riportate da Splash sono disponibili per richiesta, fra circa 85 e 128 tok/s;
non sono la velocità di completamento del task né una graduatoria generale.

Questa singola prova non dimostra convenienza frontier, generalità dei benchmark o superiorità
del profilo. Il consumo della ristrutturazione è costruzione dello strumento, non un risparmio
prodotto da questa delega.

## Limiti aperti, senza promesse implicite

- Non è ancora una dashboard; stato ed eventi sono predisposti per una presentazione futura.
- Il processo worker ha i permessi dell'utente: clone e HOME puliti non sono una sandbox OS.
- I tre task sono uno smoke iniziale; servono cambiamenti multi-file, refactor e integrazione
  rappresentativi prima di parlare di qualità generale.
- Picco GPU/unified memory non misurato. RSS dei figli è parziale e ha un ambito dichiarato.
- Uso dei token e loro completezza dipendono da runtime/harness; usage assente resta null.
- Reader supervisor disponibile, attribuzione completa fino all'approvazione ancora da dichiarare
  e verificare per ogni confronto. Nessuna tariffa né risparmio monetario inventati.
- Un endpoint esterno deve già essere attivo; non viene installato o aggiornato dal motore.
- Dipendenze progetto vanno predisposte attraverso setup esplicito, non installazioni implicite.
- Task interrotti non vengono rilanciati silenziosamente; servono review degli artefatti e nuovo submit.
- La configurazione iniziale è provvisoria e misurata soltanto nel ristretto perimetro descritto.
- Le memorie storiche non sono state riscritte o cancellate; le istruzioni attive devono indicarne
  la natura storica. L'ambiente pulito impedisce ai worker di ereditarle automaticamente.

## Priorità dopo la migrazione

1. Usare il percorso pubblico su pochi lavori reali con review; correggere difetti del prodotto
   senza trasformarli in nuove campagne di benchmark.
2. Rendere completamente riconciliabili usage e profili, includendo richieste ausiliarie.
3. Allargare il task bank solo per coprire capacità effettivamente richieste.
4. Adottare un candidato solo con dati pertinenti e rollback; risparmio “non dimostrato” finché
   il confronto completo con scrittura diretta non esiste.
5. Aggiungere una dashboard sopra lo stesso contratto, senza un secondo motore decisionale.
