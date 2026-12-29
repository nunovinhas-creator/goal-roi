# Dicionário das variáveis

Cada variável tem uma definição e uma hora a partir da qual se conhece. O motor só usa, em cada decisão, o que já existia a essa hora: `controlos.py` estraga tudo o que é posterior e confirma que nenhuma variável muda.

## Grandezas de base

| Grandeza | Definição |
|---|---|
| Margem | `Σ 1/odd − 1`, por mercado |
| Probabilidade justa `p` | método da potência: `p = (1/odd)^k`, com o `k` que faz as probabilidades somarem 1. Trata favoritos e não favoritos de maneira diferente, como a casa faz |
| Golos esperados | a média de Poisson que reproduz a probabilidade justa de Mais de na linha principal (a mais equilibrada das vivas) |
| Golos de cada equipa | o mesmo, com a linha de golos da equipa |
| Vantagem em golos | a diferença de golos entre as equipas que reproduz o handicap principal, ou o 1X2, com o total de golos do jogo e a matriz de Dixon-Coles (`ρ = −0,05`) |
| Favorito | a equipa mais provável no 1X2 à hora da decisão; sem 1X2, a do handicap |
| Valor | `odd × p − 1`, com o `p` de um momento e de uma casa que se dizem sempre |

Uma odd que desce não quer dizer que a probabilidade subiu: a margem também mexe. Por isso há dois tipos de movimento. As variáveis `d_` medem a probabilidade justa ou os golos esperados, sem margem. As variáveis `q_` medem a odd em bruto: `100 × (1 − odd final / odd inicial)`, positiva quando a odd caiu.

## Janelas

| Janela | De | A |
|---|---|---|
| `ab_6` | abertura | 6 h antes |
| `6_2` | 6 h antes | 2 h antes |
| `ab_2` | abertura | 2 h antes |
| `2_0` | 2 h antes | última fotografia antes da hora marcada |
| `ab_0` | abertura | última fotografia |

«Abertura» é a odd em vigor 24 h antes ou, se o jogo só apareceu depois, a primeira vista. Na OddsPapi é o primeiro preço do histórico. A abertura verdadeira da Pinnacle não é recolhida.

## Goal-ROI

<!-- tabela:atributos -->
| Variável | O que é | Tipo | Disponível a partir de | Usada nas decisões |
|---|---|---|---|---|
| `pF` | probabilidade do favorito (%) | nível | na hora da decisão | 6 h antes, 2 h antes, última fotografia |
| `pD` | probabilidade do empate (%) | nível | na hora da decisão | 6 h antes, 2 h antes, última fotografia |
| `lam` | golos esperados | nível | na hora da decisão | 6 h antes, 2 h antes, última fotografia |
| `sup` | vantagem do favorito em golos | nível | na hora da decisão | 6 h antes, 2 h antes, última fotografia |
| `lamN` | golos esperados do não favorito | nível | na hora da decisão | 6 h antes, 2 h antes, última fotografia |
| `lamF` | golos esperados do favorito | nível | na hora da decisão | 6 h antes, 2 h antes, última fotografia |
| `mrg_ml` | margem do 1X2 (%) | nível | na hora da decisão | 6 h antes, 2 h antes, última fotografia |
| `mrg_tot` | margem dos totais (%) | nível | na hora da decisão | 6 h antes, 2 h antes, última fotografia |
| `n_tot` | linhas de totais abertas | nível | na hora da decisão | 6 h antes, 2 h antes, última fotografia |
| `n_ah` | linhas de handicap abertas | nível | na hora da decisão | 6 h antes, 2 h antes, última fotografia |
| `inc_sup` | favorito mais forte no 1X2 do que no handicap (golos) | relação entre mercados | na hora da decisão | 6 h antes, 2 h antes, última fotografia |
| `inc_gol` | golos por equipa acima do total do jogo (golos) | relação entre mercados | na hora da decisão | 6 h antes, 2 h antes, última fotografia |
| `inc_emp` | empate acima do que os golos e o handicap dizem (pp) | relação entre mercados | na hora da decisão | 6 h antes, 2 h antes, última fotografia |
| `d_pF_ab_6` | favorito no 1X2 (pp) da abertura às 6 h | movimento | 6 h antes | 6 h antes, 2 h antes, última fotografia |
| `d_pD_ab_6` | empate (pp) da abertura às 6 h | movimento | 6 h antes | 6 h antes, 2 h antes, última fotografia |
| `d_pN_ab_6` | não favorito (pp) da abertura às 6 h | movimento | 6 h antes | 6 h antes, 2 h antes, última fotografia |
| `d_ah_ab_6` | favorito no handicap (golos) da abertura às 6 h | movimento | 6 h antes | 6 h antes, 2 h antes, última fotografia |
| `d_lam_ab_6` | golos esperados da abertura às 6 h | movimento | 6 h antes | 6 h antes, 2 h antes, última fotografia |
| `d_lF_ab_6` | golos do favorito da abertura às 6 h | movimento | 6 h antes | 6 h antes, 2 h antes, última fotografia |
| `d_lN_ab_6` | golos do não favorito da abertura às 6 h | movimento | 6 h antes | 6 h antes, 2 h antes, última fotografia |
| `q_o2.5_ab_6` | queda da odd de Mais de 2.5 (%) da abertura às 6 h | odd em bruto | 6 h antes | 6 h antes, 2 h antes, última fotografia |
| `q_u2.5_ab_6` | queda da odd de Menos de 2.5 (%) da abertura às 6 h | odd em bruto | 6 h antes | 6 h antes, 2 h antes, última fotografia |
| `q_o3.5_ab_6` | queda da odd de Mais de 3.5 (%) da abertura às 6 h | odd em bruto | 6 h antes | 6 h antes, 2 h antes, última fotografia |
| `q_u3.5_ab_6` | queda da odd de Menos de 3.5 (%) da abertura às 6 h | odd em bruto | 6 h antes | 6 h antes, 2 h antes, última fotografia |
| `d_mrg_ab_6` | margem do 1X2 (pp) da abertura às 6 h | movimento | 6 h antes | 6 h antes, 2 h antes, última fotografia |
| `x_res_ab_6` | 1X2 a mexer mais do que o handicap, a favor do favorito (golos) da abertura às 6 h | relação entre mercados | 6 h antes | 6 h antes, 2 h antes, última fotografia |
| `x_gol_ab_6` | golos por equipa a mexer mais do que o total (golos) da abertura às 6 h | relação entre mercados | 6 h antes | 6 h antes, 2 h antes, última fotografia |
| `n_mexe_ab_6` | mercados que mexeram da abertura às 6 h | relação entre mercados | 6 h antes | 6 h antes, 2 h antes, última fotografia |
| `n_golos_ab_6` | mercados de golos a subir menos a descer da abertura às 6 h | relação entre mercados | 6 h antes | 6 h antes, 2 h antes, última fotografia |
| `contra_res_ab_6` | 1X2 e handicap em sentidos contrários da abertura às 6 h | marca (0 ou 1) | 6 h antes | 6 h antes, 2 h antes, última fotografia |
| `contra_gol_ab_6` | total e golos por equipa em sentidos contrários da abertura às 6 h | marca (0 ou 1) | 6 h antes | 6 h antes, 2 h antes, última fotografia |
| `fav_golos_ab_6` | favorito e golos no mesmo sentido (1) ou em sentidos contrários (-1) da abertura às 6 h | sentido (−1, 0, 1) | 6 h antes | 6 h antes, 2 h antes, última fotografia |
| `fav_casa` | favorito joga em casa | marca (0 ou 1) | na hora da decisão | 6 h antes, 2 h antes, última fotografia |
| `topo` | liga principal | marca (0 ou 1) | na hora da decisão | 6 h antes, 2 h antes, última fotografia |
| `fem` | jogo feminino | marca (0 ou 1) | na hora da decisão | 6 h antes, 2 h antes, última fotografia |
| `jovem` | escalão jovem ou equipa B | marca (0 ou 1) | na hora da decisão | 6 h antes, 2 h antes, última fotografia |
| `fds` | sábado ou domingo | marca (0 ou 1) | na hora da decisão | 6 h antes, 2 h antes, última fotografia |
| `hora` | hora do início (UTC) | nível | na hora da decisão | 6 h antes, 2 h antes, última fotografia |
| `pais_england` | país: england | marca (0 ou 1) | na hora da decisão | 6 h antes, 2 h antes, última fotografia |
| `pais_spain` | país: spain | marca (0 ou 1) | na hora da decisão | 6 h antes, 2 h antes, última fotografia |
| `pais_italy` | país: italy | marca (0 ou 1) | na hora da decisão | 6 h antes, 2 h antes, última fotografia |
| `pais_israel` | país: israel | marca (0 ou 1) | na hora da decisão | 6 h antes, 2 h antes, última fotografia |
| `pais_portugal` | país: portugal | marca (0 ou 1) | na hora da decisão | 6 h antes, 2 h antes, última fotografia |
| `pais_france` | país: france | marca (0 ou 1) | na hora da decisão | 6 h antes, 2 h antes, última fotografia |
| `pais_turkey` | país: turkey | marca (0 ou 1) | na hora da decisão | 6 h antes, 2 h antes, última fotografia |
| `pais_saudi arabia` | país: saudi arabia | marca (0 ou 1) | na hora da decisão | 6 h antes, 2 h antes, última fotografia |
| `pF_ab` | probabilidade do favorito na abertura (%) | nível | abertura | 2 h antes, última fotografia |
| `lam_ab` | golos esperados na abertura | nível | abertura | 2 h antes, última fotografia |
| `d_pF_6_2` | favorito no 1X2 (pp) das 6 h às 2 h | movimento | 2 h antes | 2 h antes, última fotografia |
| `d_pD_6_2` | empate (pp) das 6 h às 2 h | movimento | 2 h antes | 2 h antes, última fotografia |
| `d_pN_6_2` | não favorito (pp) das 6 h às 2 h | movimento | 2 h antes | 2 h antes, última fotografia |
| `d_ah_6_2` | favorito no handicap (golos) das 6 h às 2 h | movimento | 2 h antes | 2 h antes, última fotografia |
| `d_lam_6_2` | golos esperados das 6 h às 2 h | movimento | 2 h antes | 2 h antes, última fotografia |
| `d_lF_6_2` | golos do favorito das 6 h às 2 h | movimento | 2 h antes | 2 h antes, última fotografia |
| `d_lN_6_2` | golos do não favorito das 6 h às 2 h | movimento | 2 h antes | 2 h antes, última fotografia |
| `q_o2.5_6_2` | queda da odd de Mais de 2.5 (%) das 6 h às 2 h | odd em bruto | 2 h antes | 2 h antes, última fotografia |
| `q_u2.5_6_2` | queda da odd de Menos de 2.5 (%) das 6 h às 2 h | odd em bruto | 2 h antes | 2 h antes, última fotografia |
| `q_o3.5_6_2` | queda da odd de Mais de 3.5 (%) das 6 h às 2 h | odd em bruto | 2 h antes | 2 h antes, última fotografia |
| `q_u3.5_6_2` | queda da odd de Menos de 3.5 (%) das 6 h às 2 h | odd em bruto | 2 h antes | 2 h antes, última fotografia |
| `d_mrg_6_2` | margem do 1X2 (pp) das 6 h às 2 h | movimento | 2 h antes | 2 h antes, última fotografia |
| `x_res_6_2` | 1X2 a mexer mais do que o handicap, a favor do favorito (golos) das 6 h às 2 h | relação entre mercados | 2 h antes | 2 h antes, última fotografia |
| `x_gol_6_2` | golos por equipa a mexer mais do que o total (golos) das 6 h às 2 h | relação entre mercados | 2 h antes | 2 h antes, última fotografia |
| `n_mexe_6_2` | mercados que mexeram das 6 h às 2 h | relação entre mercados | 2 h antes | 2 h antes, última fotografia |
| `n_golos_6_2` | mercados de golos a subir menos a descer das 6 h às 2 h | relação entre mercados | 2 h antes | 2 h antes, última fotografia |
| `contra_res_6_2` | 1X2 e handicap em sentidos contrários das 6 h às 2 h | marca (0 ou 1) | 2 h antes | 2 h antes, última fotografia |
| `contra_gol_6_2` | total e golos por equipa em sentidos contrários das 6 h às 2 h | marca (0 ou 1) | 2 h antes | 2 h antes, última fotografia |
| `fav_golos_6_2` | favorito e golos no mesmo sentido (1) ou em sentidos contrários (-1) das 6 h às 2 h | sentido (−1, 0, 1) | 2 h antes | 2 h antes, última fotografia |
| `d_pF_ab_2` | favorito no 1X2 (pp) da abertura às 2 h | movimento | 2 h antes | 2 h antes |
| `d_pD_ab_2` | empate (pp) da abertura às 2 h | movimento | 2 h antes | 2 h antes |
| `d_pN_ab_2` | não favorito (pp) da abertura às 2 h | movimento | 2 h antes | 2 h antes |
| `d_ah_ab_2` | favorito no handicap (golos) da abertura às 2 h | movimento | 2 h antes | 2 h antes |
| `d_lam_ab_2` | golos esperados da abertura às 2 h | movimento | 2 h antes | 2 h antes |
| `d_lF_ab_2` | golos do favorito da abertura às 2 h | movimento | 2 h antes | 2 h antes |
| `d_lN_ab_2` | golos do não favorito da abertura às 2 h | movimento | 2 h antes | 2 h antes |
| `q_o2.5_ab_2` | queda da odd de Mais de 2.5 (%) da abertura às 2 h | odd em bruto | 2 h antes | 2 h antes |
| `q_u2.5_ab_2` | queda da odd de Menos de 2.5 (%) da abertura às 2 h | odd em bruto | 2 h antes | 2 h antes |
| `q_o3.5_ab_2` | queda da odd de Mais de 3.5 (%) da abertura às 2 h | odd em bruto | 2 h antes | 2 h antes |
| `q_u3.5_ab_2` | queda da odd de Menos de 3.5 (%) da abertura às 2 h | odd em bruto | 2 h antes | 2 h antes |
| `d_mrg_ab_2` | margem do 1X2 (pp) da abertura às 2 h | movimento | 2 h antes | 2 h antes |
| `x_res_ab_2` | 1X2 a mexer mais do que o handicap, a favor do favorito (golos) da abertura às 2 h | relação entre mercados | 2 h antes | 2 h antes |
| `x_gol_ab_2` | golos por equipa a mexer mais do que o total (golos) da abertura às 2 h | relação entre mercados | 2 h antes | 2 h antes |
| `n_mexe_ab_2` | mercados que mexeram da abertura às 2 h | relação entre mercados | 2 h antes | 2 h antes |
| `n_golos_ab_2` | mercados de golos a subir menos a descer da abertura às 2 h | relação entre mercados | 2 h antes | 2 h antes |
| `contra_res_ab_2` | 1X2 e handicap em sentidos contrários da abertura às 2 h | marca (0 ou 1) | 2 h antes | 2 h antes |
| `contra_gol_ab_2` | total e golos por equipa em sentidos contrários da abertura às 2 h | marca (0 ou 1) | 2 h antes | 2 h antes |
| `fav_golos_ab_2` | favorito e golos no mesmo sentido (1) ou em sentidos contrários (-1) da abertura às 2 h | sentido (−1, 0, 1) | 2 h antes | 2 h antes |
| `inv_F` | inversão do movimento (favorito): 1 desceu e subiu, -1 subiu e desceu | sentido (−1, 0, 1) | 2 h antes | 2 h antes, última fotografia |
| `cont_F` | movimento que continua (favorito): 1 sempre a subir, -1 sempre a descer | sentido (−1, 0, 1) | 2 h antes | 2 h antes, última fotografia |
| `volta_F` | mexeu e voltou ao ponto de partida (favorito) | marca (0 ou 1) | 2 h antes | 2 h antes, última fotografia |
| `inv_ah` | inversão do movimento (favorito no handicap): 1 desceu e subiu, -1 subiu e desceu | sentido (−1, 0, 1) | 2 h antes | 2 h antes, última fotografia |
| `cont_ah` | movimento que continua (favorito no handicap): 1 sempre a subir, -1 sempre a descer | sentido (−1, 0, 1) | 2 h antes | 2 h antes, última fotografia |
| `volta_ah` | mexeu e voltou ao ponto de partida (favorito no handicap) | marca (0 ou 1) | 2 h antes | 2 h antes, última fotografia |
| `inv_gol` | inversão do movimento (golos): 1 desceu e subiu, -1 subiu e desceu | sentido (−1, 0, 1) | 2 h antes | 2 h antes, última fotografia |
| `cont_gol` | movimento que continua (golos): 1 sempre a subir, -1 sempre a descer | sentido (−1, 0, 1) | 2 h antes | 2 h antes, última fotografia |
| `volta_gol` | mexeu e voltou ao ponto de partida (golos) | marca (0 ou 1) | 2 h antes | 2 h antes, última fotografia |
| `d_pF_2_0` | favorito no 1X2 (pp) das 2 h ao início | movimento | última fotografia | última fotografia |
| `d_pD_2_0` | empate (pp) das 2 h ao início | movimento | última fotografia | última fotografia |
| `d_pN_2_0` | não favorito (pp) das 2 h ao início | movimento | última fotografia | última fotografia |
| `d_ah_2_0` | favorito no handicap (golos) das 2 h ao início | movimento | última fotografia | última fotografia |
| `d_lam_2_0` | golos esperados das 2 h ao início | movimento | última fotografia | última fotografia |
| `d_lF_2_0` | golos do favorito das 2 h ao início | movimento | última fotografia | última fotografia |
| `d_lN_2_0` | golos do não favorito das 2 h ao início | movimento | última fotografia | última fotografia |
| `q_o2.5_2_0` | queda da odd de Mais de 2.5 (%) das 2 h ao início | odd em bruto | última fotografia | última fotografia |
| `q_u2.5_2_0` | queda da odd de Menos de 2.5 (%) das 2 h ao início | odd em bruto | última fotografia | última fotografia |
| `q_o3.5_2_0` | queda da odd de Mais de 3.5 (%) das 2 h ao início | odd em bruto | última fotografia | última fotografia |
| `q_u3.5_2_0` | queda da odd de Menos de 3.5 (%) das 2 h ao início | odd em bruto | última fotografia | última fotografia |
| `d_mrg_2_0` | margem do 1X2 (pp) das 2 h ao início | movimento | última fotografia | última fotografia |
| `x_res_2_0` | 1X2 a mexer mais do que o handicap, a favor do favorito (golos) das 2 h ao início | relação entre mercados | última fotografia | última fotografia |
| `x_gol_2_0` | golos por equipa a mexer mais do que o total (golos) das 2 h ao início | relação entre mercados | última fotografia | última fotografia |
| `n_mexe_2_0` | mercados que mexeram das 2 h ao início | relação entre mercados | última fotografia | última fotografia |
| `n_golos_2_0` | mercados de golos a subir menos a descer das 2 h ao início | relação entre mercados | última fotografia | última fotografia |
| `contra_res_2_0` | 1X2 e handicap em sentidos contrários das 2 h ao início | marca (0 ou 1) | última fotografia | última fotografia |
| `contra_gol_2_0` | total e golos por equipa em sentidos contrários das 2 h ao início | marca (0 ou 1) | última fotografia | última fotografia |
| `fav_golos_2_0` | favorito e golos no mesmo sentido (1) ou em sentidos contrários (-1) das 2 h ao início | sentido (−1, 0, 1) | última fotografia | última fotografia |
| `d_pF_ab_0` | favorito no 1X2 (pp) da abertura ao início | movimento | última fotografia | última fotografia |
| `d_pD_ab_0` | empate (pp) da abertura ao início | movimento | última fotografia | última fotografia |
| `d_pN_ab_0` | não favorito (pp) da abertura ao início | movimento | última fotografia | última fotografia |
| `d_ah_ab_0` | favorito no handicap (golos) da abertura ao início | movimento | última fotografia | última fotografia |
| `d_lam_ab_0` | golos esperados da abertura ao início | movimento | última fotografia | última fotografia |
| `d_lF_ab_0` | golos do favorito da abertura ao início | movimento | última fotografia | última fotografia |
| `d_lN_ab_0` | golos do não favorito da abertura ao início | movimento | última fotografia | última fotografia |
| `q_o2.5_ab_0` | queda da odd de Mais de 2.5 (%) da abertura ao início | odd em bruto | última fotografia | última fotografia |
| `q_u2.5_ab_0` | queda da odd de Menos de 2.5 (%) da abertura ao início | odd em bruto | última fotografia | última fotografia |
| `q_o3.5_ab_0` | queda da odd de Mais de 3.5 (%) da abertura ao início | odd em bruto | última fotografia | última fotografia |
| `q_u3.5_ab_0` | queda da odd de Menos de 3.5 (%) da abertura ao início | odd em bruto | última fotografia | última fotografia |
| `d_mrg_ab_0` | margem do 1X2 (pp) da abertura ao início | movimento | última fotografia | última fotografia |
| `x_res_ab_0` | 1X2 a mexer mais do que o handicap, a favor do favorito (golos) da abertura ao início | relação entre mercados | última fotografia | última fotografia |
| `x_gol_ab_0` | golos por equipa a mexer mais do que o total (golos) da abertura ao início | relação entre mercados | última fotografia | última fotografia |
| `n_mexe_ab_0` | mercados que mexeram da abertura ao início | relação entre mercados | última fotografia | última fotografia |
| `n_golos_ab_0` | mercados de golos a subir menos a descer da abertura ao início | relação entre mercados | última fotografia | última fotografia |
| `contra_res_ab_0` | 1X2 e handicap em sentidos contrários da abertura ao início | marca (0 ou 1) | última fotografia | última fotografia |
| `contra_gol_ab_0` | total e golos por equipa em sentidos contrários da abertura ao início | marca (0 ou 1) | última fotografia | última fotografia |
| `fav_golos_ab_0` | favorito e golos no mesmo sentido (1) ou em sentidos contrários (-1) da abertura ao início | sentido (−1, 0, 1) | última fotografia | última fotografia |
| `inv_n_F` | número de inversões, favorito (pp) | percurso | percurso completo: última fotografia | última fotografia |
| `mud_n_F` | fotografias em que mexeu, favorito (pp) | percurso | percurso completo: última fotografia | última fotografia |
| `efic_F` | percurso directo (1) ou aos ziguezagues (0), favorito (pp) | percurso | percurso completo: última fotografia | última fotografia |
| `ampl_F` | distância entre o máximo e o mínimo, favorito (pp) | percurso | percurso completo: última fotografia | última fotografia |
| `total_F` | movimento total, somando todos os passos, favorito (pp) | percurso | percurso completo: última fotografia | última fotografia |
| `vol_F` | movimento total em percentagem do nível de abertura, favorito (pp) | percurso | percurso completo: última fotografia | última fotografia |
| `acel_F` | aceleração: movimento da última hora menos o da hora anterior, favorito (pp) | percurso | percurso completo: última fotografia | última fotografia |
| `corr_F` | maior série de passos no mesmo sentido, favorito (pp) | percurso | percurso completo: última fotografia | última fotografia |
| `ult60_F` | movimento nos últimos 60 min, favorito (pp) | percurso | percurso completo: última fotografia | última fotografia |
| `ult180_F` | movimento nos últimos 180 min, favorito (pp) | percurso | percurso completo: última fotografia | última fotografia |
| `pico_F` | maior movimento em 60 min, favorito (pp) | percurso | percurso completo: última fotografia | última fotografia |
| `hpico_F` | horas antes do início em que foi o maior movimento, favorito (pp) | percurso | percurso completo: última fotografia | última fotografia |
| `h1_F` | horas antes do início do 1.º movimento forte, favorito (pp) | percurso | percurso completo: última fotografia | última fotografia |
| `recuo_F` | parte do movimento que foi desfeita, favorito (pp) | percurso | percurso completo: última fotografia | última fotografia |
| `inv_n_ah` | número de inversões, favorito no handicap (golos) | percurso | percurso completo: última fotografia | última fotografia |
| `mud_n_ah` | fotografias em que mexeu, favorito no handicap (golos) | percurso | percurso completo: última fotografia | última fotografia |
| `efic_ah` | percurso directo (1) ou aos ziguezagues (0), favorito no handicap (golos) | percurso | percurso completo: última fotografia | última fotografia |
| `ampl_ah` | distância entre o máximo e o mínimo, favorito no handicap (golos) | percurso | percurso completo: última fotografia | última fotografia |
| `total_ah` | movimento total, somando todos os passos, favorito no handicap (golos) | percurso | percurso completo: última fotografia | última fotografia |
| `acel_ah` | aceleração: movimento da última hora menos o da hora anterior, favorito no handicap (golos) | percurso | percurso completo: última fotografia | última fotografia |
| `corr_ah` | maior série de passos no mesmo sentido, favorito no handicap (golos) | percurso | percurso completo: última fotografia | última fotografia |
| `ult60_ah` | movimento nos últimos 60 min, favorito no handicap (golos) | percurso | percurso completo: última fotografia | última fotografia |
| `ult180_ah` | movimento nos últimos 180 min, favorito no handicap (golos) | percurso | percurso completo: última fotografia | última fotografia |
| `pico_ah` | maior movimento em 60 min, favorito no handicap (golos) | percurso | percurso completo: última fotografia | última fotografia |
| `hpico_ah` | horas antes do início em que foi o maior movimento, favorito no handicap (golos) | percurso | percurso completo: última fotografia | última fotografia |
| `h1_ah` | horas antes do início do 1.º movimento forte, favorito no handicap (golos) | percurso | percurso completo: última fotografia | última fotografia |
| `recuo_ah` | parte do movimento que foi desfeita, favorito no handicap (golos) | percurso | percurso completo: última fotografia | última fotografia |
| `inv_n_gol` | número de inversões, golos esperados | percurso | percurso completo: última fotografia | última fotografia |
| `mud_n_gol` | fotografias em que mexeu, golos esperados | percurso | percurso completo: última fotografia | última fotografia |
| `efic_gol` | percurso directo (1) ou aos ziguezagues (0), golos esperados | percurso | percurso completo: última fotografia | última fotografia |
| `ampl_gol` | distância entre o máximo e o mínimo, golos esperados | percurso | percurso completo: última fotografia | última fotografia |
| `total_gol` | movimento total, somando todos os passos, golos esperados | percurso | percurso completo: última fotografia | última fotografia |
| `vol_gol` | movimento total em percentagem do nível de abertura, golos esperados | percurso | percurso completo: última fotografia | última fotografia |
| `acel_gol` | aceleração: movimento da última hora menos o da hora anterior, golos esperados | percurso | percurso completo: última fotografia | última fotografia |
| `corr_gol` | maior série de passos no mesmo sentido, golos esperados | percurso | percurso completo: última fotografia | última fotografia |
| `ult60_gol` | movimento nos últimos 60 min, golos esperados | percurso | percurso completo: última fotografia | última fotografia |
| `ult180_gol` | movimento nos últimos 180 min, golos esperados | percurso | percurso completo: última fotografia | última fotografia |
| `pico_gol` | maior movimento em 60 min, golos esperados | percurso | percurso completo: última fotografia | última fotografia |
| `hpico_gol` | horas antes do início em que foi o maior movimento, golos esperados | percurso | percurso completo: última fotografia | última fotografia |
| `h1_gol` | horas antes do início do 1.º movimento forte, golos esperados | percurso | percurso completo: última fotografia | última fotografia |
| `recuo_gol` | parte do movimento que foi desfeita, golos esperados | percurso | percurso completo: última fotografia | última fotografia |
| `ordem` | quem mexeu primeiro: 1 resultado, 0 ao mesmo tempo, -1 golos | sentido (−1, 0, 1) | percurso completo: última fotografia | última fotografia |
<!-- fim -->

### Como se calcula o percurso

Usa a série completa da recolha própria, de 20 em 20 minutos, nas últimas 24 h. Três linhas: favorito no 1X2 (pp), favorito no handicap (golos) e golos esperados. `x` é o valor em cada ponto, `s` o passo entre pontos seguidos.

| Variável | Fórmula |
|---|---|
| `total_` | soma dos passos em valor absoluto |
| `vol_` | 100 × o movimento total, a dividir pelo nível na abertura |
| `efic_` | distância entre a abertura e o fim, a dividir pelo movimento total: 1 é um percurso a direito, 0 é um vaivém |
| `ampl_` | máximo menos mínimo |
| `inv_n_` | número de inversões de pelo menos 1 pp (favorito) ou 0,05 golos |
| `corr_` | maior número de passos seguidos no mesmo sentido |
| `mud_n_` | número de fotografias em que o valor mudou |
| `ult60_`, `ult180_` | movimento nos últimos 60 e 180 minutos |
| `acel_` | movimento da última hora menos o da hora anterior |
| `pico_`, `hpico_` | maior movimento em 60 minutos, e quantas horas antes do início |
| `h1_` | horas antes do início em que o afastamento da abertura chegou a 1,5 pp ou 0,08 golos |
| `recuo_` | parte do maior afastamento que foi desfeita até ao fim |
| `inv_`, `cont_`, `volta_` | compara as duas últimas janelas: inverteu, continuou, voltou ao ponto de partida |
| `ordem` | quem fez primeiro o movimento forte: o resultado (1X2 ou handicap) ou os golos |

### Sequências

Um acontecimento é um mercado a afastar-se um passo do nível do acontecimento anterior: favorito no 1X2 (1,5 pp), favorito no handicap (0,08 golos), empate (0,8 pp) e golos esperados (0,08). Uma sequência é até três acontecimentos por ordem, em fotografias diferentes. Dois na mesma fotografia são simultâneos e não têm ordem.

## Europa

Só há dois instantes, sem hora: a odd de sexta ou terça e a de fecho. A probabilidade justa vem da média das casas; as apostas são liquidadas à odd da Bet365. O estudo que compara casas (`casas.py`) usa a probabilidade justa da Pinnacle e a odd de cada casa.

<!-- tabela:atributos_europa -->
| Variável | O que é | Tipo | Disponível a partir de | Usada nas decisões |
|---|---|---|---|---|
| `pF` | probabilidade do favorito (%) | nível | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `pD` | probabilidade do empate (%) | nível | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `lam` | golos esperados | nível | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `sup` | vantagem do favorito em golos | nível | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `inc_sup` | favorito mais forte no 1X2 do que no handicap (golos) | relação entre mercados | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `inc_emp` | empate acima do que os golos e o handicap dizem (pp) | relação entre mercados | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `dif_pin_F` | favorito na Pinnacle acima da média das casas (pp) | relação entre mercados | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `dif_pin_D` | empate na Pinnacle acima da média das casas (pp) | relação entre mercados | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `dif_pin_O` | Mais de 2,5 na Pinnacle acima da média das casas (pp) | relação entre mercados | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `dif_pin_ah` | favorito no handicap da Pinnacle acima da média (golos) | relação entre mercados | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `dif_b365_F` | favorito na Bet365 acima da média das casas (pp) | relação entre mercados | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `dif_b365_D` | empate na Bet365 acima da média das casas (pp) | relação entre mercados | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `dif_b365_O` | Mais de 2,5 na Bet365 acima da média das casas (pp) | relação entre mercados | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `dif_b365_ah` | favorito no handicap da Bet365 acima da média (golos) | relação entre mercados | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `fav_casa` | favorito joga em casa | marca (0 ou 1) | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `grande` | cinco grandes ligas | marca (0 ou 1) | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `liga_B1` | liga B1 | marca (0 ou 1) | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `liga_D1` | liga D1 | marca (0 ou 1) | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `liga_D2` | liga D2 | marca (0 ou 1) | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `liga_E0` | liga E0 | marca (0 ou 1) | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `liga_E1` | liga E1 | marca (0 ou 1) | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `liga_E2` | liga E2 | marca (0 ou 1) | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `liga_E3` | liga E3 | marca (0 ou 1) | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `liga_F1` | liga F1 | marca (0 ou 1) | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `liga_F2` | liga F2 | marca (0 ou 1) | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `liga_G1` | liga G1 | marca (0 ou 1) | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `liga_I1` | liga I1 | marca (0 ou 1) | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `liga_I2` | liga I2 | marca (0 ou 1) | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `liga_N1` | liga N1 | marca (0 ou 1) | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `liga_P1` | liga P1 | marca (0 ou 1) | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `liga_SC0` | liga SC0 | marca (0 ou 1) | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `liga_SP1` | liga SP1 | marca (0 ou 1) | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `liga_SP2` | liga SP2 | marca (0 ou 1) | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `liga_T1` | liga T1 | marca (0 ou 1) | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `fds` | sábado ou domingo | marca (0 ou 1) | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `hora` | hora do início (Reino Unido) | nível | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `mes` | meses desde Agosto | nível | na hora da decisão | odd de sexta ou terça e odd de fecho |
| `d_pF_ab_0` | favorito no 1X2 (pp) da odd pré ao fecho | movimento | fecho | odd de fecho |
| `d_pD_ab_0` | empate (pp) da odd pré ao fecho | movimento | fecho | odd de fecho |
| `d_pN_ab_0` | não favorito (pp) da odd pré ao fecho | movimento | fecho | odd de fecho |
| `d_ah_ab_0` | favorito no handicap (golos) da odd pré ao fecho | movimento | fecho | odd de fecho |
| `d_lam_ab_0` | golos esperados da odd pré ao fecho | movimento | fecho | odd de fecho |
| `q_fav_ab_0` | queda da odd: favorito, Bet365 (%) da odd pré ao fecho | odd em bruto | fecho | odd de fecho |
| `q_emp_ab_0` | queda da odd: empate, Bet365 (%) da odd pré ao fecho | odd em bruto | fecho | odd de fecho |
| `q_nfav_ab_0` | queda da odd: não favorito, Bet365 (%) da odd pré ao fecho | odd em bruto | fecho | odd de fecho |
| `q_o2.5_ab_0` | queda da odd: Mais de 2,5, Bet365 (%) da odd pré ao fecho | odd em bruto | fecho | odd de fecho |
| `q_u2.5_ab_0` | queda da odd: Menos de 2,5, Bet365 (%) da odd pré ao fecho | odd em bruto | fecho | odd de fecho |
| `x_res_ab_0` | 1X2 a mexer mais do que o handicap, a favor do favorito (golos) da odd pré ao fecho | relação entre mercados | fecho | odd de fecho |
| `contra_res_ab_0` | 1X2 e handicap em sentidos contrários da odd pré ao fecho | marca (0 ou 1) | fecho | odd de fecho |
| `fav_golos_ab_0` | favorito e golos no mesmo sentido (1) ou em sentidos contrários (-1) da odd pré ao fecho | sentido (−1, 0, 1) | fecho | odd de fecho |
| `n_mexe_ab_0` | mercados que mexeram da odd pré ao fecho | relação entre mercados | fecho | odd de fecho |
| `d_pin_F_ab_0` | favorito a mexer mais na Pinnacle do que na média (pp) da odd pré ao fecho | relação entre mercados | fecho | odd de fecho |
| `d_pin_O_ab_0` | Mais de 2,5 a mexer mais na Pinnacle do que na média (pp) da odd pré ao fecho | relação entre mercados | fecho | odd de fecho |
<!-- fim -->

## Das variáveis às condições

Cada variável dá várias condições («átomos»). Os limiares saem só dos jogos de treino, arredondados a dois algarismos.

| Tipo | Condições |
|---|---|
| Movimento, odd em bruto, relação com sinal | para cima ou para baixo, a partir dos percentis 50, 70, 85 e 95 do tamanho do movimento; e «parado», até ao percentil 25 |
| Nível | até ao percentil 10 ou 25, entre 25 e 50, entre 50 e 75, acima de 75 ou de 90 |
| Contagens até 12 valores | cada corte, para cima e para baixo |
| Marcas | sim e não |

Só ficam as que apanham entre 4 % e 60 % dos jogos de treino.

## Apostas testadas

25 no Goal-ROI: 1X2 (favorito, empate, não favorito, casa, visitante), handicap principal (favorito, não favorito, casa, visitante), Mais e Menos golos na linha principal e em 1,5, 2,5 e 3,5, e Mais e Menos golos de cada equipa (casa, visitante, favorito, não favorito). 11 na Europa, onde não há golos por equipa nem outras linhas. Odds de 1,10 a 15.
