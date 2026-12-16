# 0003 — Publicar o estado antes de enviar avisos

**Contexto.** O runner do GitHub pode morrer a qualquer momento. Se um aviso sair antes de o estado que o regista estar
guardado, a execução seguinte não sabe que ele saiu e repete-o.

**Decisão.** No ciclo principal, o relatório e as intenções são publicados no `main` antes de qualquer aviso
(`NOTIFY_DURABLE=git`). Cada aviso é primeiro registado como intenção (registo só de acréscimo) e só depois enviado.
Uma intenção sem resultado conhecido fica *incerta* e nunca é reenviada.

**Rejeitado.** Enviar e depois gravar (duplicados possíveis); reenviar intenções incertas (duplicados possíveis).

**Consequências.** Garantia de *no máximo uma vez*: numa queda rara, um aviso pode perder-se, mas nunca sai duas vezes.
O canal Stake recupera sozinho da queda entre as duas gravações do seu estado (registo um evento à frente);
qualquer outra incoerência bloqueia-o ([`runbooks.md`](../runbooks.md) §2).
