# Contrato do `report.json`

Gerado por `python -m scangoal.report_schema --write-doc` a partir de `scangoal/report_schema.py`. Não editar à mão.

Versão: `{"name": "goal-roi/report", "version": 2}` na chave `schema`. A versão sobe quando uma chave é retirada, muda de tipo ou de significado; uma chave nova só tem de ser declarada.

## Topo

| Chave | Tipo | Significado | Lida por |
|---|---|---|---|
| `schema` | objeto | Nome e versão deste contrato. | consumidores que queiram verificar compatibilidade |
| `generated_at_utc` | texto | Relógio do relatório (ISO 8601 UTC): tudo o resto é o que o sistema sabia neste instante. | dashboard, v6, notify, certification, llm, scripts de corte |
| `messages` | inteiro | Mensagens do bot lidas (todas as versões contam uma vez). | dashboard, v6, scripts de auditoria |
| `types` | objeto | Contagem de mensagens por tipo de sinal. | v6 |
| `unparsed` | inteiro | Mensagens que o parser não reconheceu. | dashboard, v6 |
| `unparsed_samples` | lista | Cabeçalhos das últimas 10 mensagens não reconhecidas. | testes v6 |
| `excluded_first_seen_with_result` | inteiro | Apostas excluídas: já tinham resultado quando foram lidas pela primeira vez. | dashboard, v6 |
| `excluded_edited_before_seen` | inteiro | Apostas excluídas: editadas antes da primeira leitura. | dashboard, v6 |
| `excluded_burst` | inteiro | Apostas excluídas: rajada de mensagens (leitura tardia em bloco). | dashboard, v6 |
| `excluded_low_odds` | inteiro | Apostas excluídas: odd abaixo do mínimo (parser.MIN_ODDS). | dashboard, v6 |
| `audit` | objeto | Contadores de qualidade dos dados (versões, desacordos com a marca do bot, fontes de resultados, ...). | dashboard, v6, notify, scripts de auditoria |
| `unique_bets` | inteiro | Apostas únicas pela regra fixa. | dashboard, v6, scripts de auditoria |
| `settled_bets` | inteiro | Apostas únicas com resultado liquidado. | dashboard, v6, notify, scripts de auditoria |
| `unsettled_market` | inteiro | Apostas com resultado final conhecido mas mercado não liquidável por ele. | v6 |
| `first_signal_utc` | texto ou null | Hora do primeiro sinal com aposta (None sem apostas). | dashboard, v6 |
| `min_settled` | inteiro | Mínimo de resultados para o cérebro mudar o estado de uma hipótese (report.MIN_SETTLED). | dashboard |
| `groups` | objeto | Resumo por grupo de sinais (tipo e fase). | dashboard, v6, notify, llm_eval, strategy_board |
| `accuracy` | objeto | Taxa de acerto por tipo, só apostas elegíveis. | dashboard, v6, scripts de auditoria |
| `insights` | objeto | Análise e interpretação sem LLM (scangoal/insights.py). | dashboard, v6 |
| `brain` | objeto | Cérebro de hipóteses: ver a tabela `brain` abaixo. | dashboard, v6, notify, certification, llm |
| `simulation` | objeto | Simulador de banca. | dashboard, v6 |
| `operational` | objeto | Evidência operacional (sinais decidíveis na hora). | dashboard, notify, scripts de corte |
| `questions` | objeto | Perguntas pré-definidas (exploratórias). | dashboard, v6 |
| `reference_decidable` | objeto | Referência de sinais decidíveis por grupo (auditoria). | nenhum consumidor no repositório |
| `recent_bets` | lista | Últimas 60 apostas, mais recente primeiro. | dashboard, v6 |
| `unsettled` | lista | Até 60 apostas por liquidar. | dashboard, v6 |
| `matches` | objeto | Histórias dos jogos das últimas apostas. | dashboard, v6, brain, dropping_odds_alerts |
| `timeline` | lista | Linha do tempo das apostas (até 600 pontos). | dashboard, v6, notify |
| `daily` | lista | Resumo por dia. | dashboard, v6, notify |
| `polymarket_over25` | lista | Indícios Polymarket Over 2,5 pré-jogo. | v6, notify |

## `brain`

| Chave | Tipo | Significado | Lida por |
|---|---|---|---|
| `rules` | objeto | Regras e limiares em vigor no cérebro. | dashboard, v6, shadow, scripts |
| `status_rules` | texto | Identificador das regras de estado (muda a referência dos avisos de estado). | notify, certification, scripts de corte |
| `evidence_scope` | texto | Âmbito da evidência usada nos estados. | v6, notify, scripts de corte |
| `eligibility` | objeto | Contagens de exclusão por motivo de elegibilidade. | dashboard, v6 |
| `hypotheses` | inteiro | Hipóteses no registo visíveis neste relógio. | dashboard, v6, notify, llm_eval |
| `tested` | inteiro | Hipóteses com jogos suficientes para serem testadas. | dashboard, v6, scripts |
| `corrected_bar` | número ou null | Fasquia corrigida para comparações múltiplas (descritiva). | scripts de auditoria |
| `expected_by_chance` | inteiro ou número | Quantas hipóteses "boas" seriam de esperar por acaso. | dashboard, v6 |
| `multiplicity` | objeto | Controlo de comparações múltiplas. | dashboard, v6, scripts |
| `counts` | objeto | Hipóteses por estado. | dashboard, v6, notify, strategy_board |
| `exploratory` | objeto | Avaliação exploratória (inclui sinais não elegíveis; nunca certifica). | scripts de corte |
| `top` | lista | Hipóteses em destaque com estatísticas completas. | dashboard, v6, notify, llm |
| `abandoned` | lista | Hipóteses abandonadas. | v6 |
| `status_list` | objeto | Estado de cada hipótese (referência dos avisos de mudança de estado). | dashboard, v6, notify, certification |
| `board` | objeto | Quadro em destaque: melhores e piores táticas apostáveis. | dashboard |
| `agenda` | objeto | Sinais em aberto que encaixam nas melhores táticas. | dashboard, v6 |
| `watch` | lista | Oportunidades atuais para avisos (só as ainda apostáveis neste relógio). | dashboard, v6, notify |
| `track` | objeto | Acompanhamento das hipóteses propostas. | dashboard, v6, llm |
| `walk_forward` | objeto | Validação walk-forward. | dashboard, v6, scripts |
| `validation` | objeto | Estado da certificação (registo de seleções, provas). | dashboard, v6, notify, certification |
| `strategy_board` | objeto | Quadro de estratégias. | dashboard, v6, llm |
| `presentation` | objeto | Apresentação por hipótese (estado, certificado, ...). Desde a versão 2, os jogos de cada hipótese são índices `game_idx` na lista única `games` (antes: `game_ids` com os nomes). | dashboard, notify |
| `llm` | lista | Hipóteses propostas pelo investigador (LLM). | dashboard, v6, llm |
| `llm_total` | inteiro | Total de hipóteses do investigador. | dashboard, v6 |
| `llm_runs` | inteiro | Execuções do investigador. | dashboard, v6 |
| `llm_last_run_utc` | texto ou null | Última execução do investigador. | v6 |
| `llm_last_outcome` | texto ou null | Resultado da última execução do investigador. | v6 |
| `llm_today` | objeto | Consumo do investigador hoje. | dashboard, v6, notify |
| `llm_evaluation` | objeto | Avaliação científica do investigador (PR 4). | dashboard, v6 |
| `notes` | lista | Notas recentes do investigador (até 12). | dashboard, v6 |
| `entry_points` | lista | Pontos de entrada (resumo por minuto do sinal). | dashboard |
