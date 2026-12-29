# Progresso ? Bot Discord (server) sobre o scraper Clippia

Origem: elicita??o (Red Team / Pre-mortem / Escape Room+Tree+YAGNI) sobre o sistema real
(app/factories/scraper/cli.py 77,8 KB, prateleira data/campaigns/ 57 pastas, settings/scraper.yaml).
Decis?es do usu?rio (2026-12-29): intera??o por BOT?ES+SELECT (n?o comandos slash);
canais: 1 p?blico de COMPRA (painel) + 1 PRIVADO com as consultas do usu?rio.

## Desenho fechado (cortar, n?o somar)
- Coletor fica na m?quina do operador (IP residencial + sess?o CR assistida). Servidor NUNCA roda fetcher
  nem guarda sess?o CR: s? l? publica??o read-only da prateleira (atual.json sincronizado).
- Servidor = 1 processo: bot Discord + SQLite (WAL) de cr?ditos. Sem Redis/Postgres/API web no MVP.
- Pagamento cripto MANUAL no MVP (tx-hash -> lan?amento do operador); gateway (NOWPayments/BTCPay)
  s? com volume. Stripe cortado.

## Fluxo do usu?rio (sem digitar comando)
1. Canal p?blico #comprar: painel fixo (embed + 2 bot?es):
   - [Ver pacotes] -> embed com pacotes (US$5/5, US$10/12, US$30/45; gr?tis=preview top-3)
   - [Comprar] -> select de pacote -> endere?o/QR + instru??es; bot?o [J? paguei] -> modal do tx-hash
     (operador confere e credita; bot confirma na DM/canal privado)
   - [Buscar campanha] -> modal colando o link CR -> cria THREAD PRIVADA do usu?rio na hora
     (ou DM) e entrega o embed l?; a consulta fica salva nesse canal/thread.
2. Canal privado (thread por usu?rio, vis?vel s? p/ ele+staff): embed da consulta com
   seletor/pagina??o (bot?es Anterior/Pr?ximo e select de plataforma), selo
   "atualizada h? Xh", avisos do snapshot (top10 indispon?vel etc.), saldo embutido.
   Preview gr?tis = truncado (top-3, sem links completos); pago = completo.
3. Operador: canal privado #bot-logs (vendas/erros/sess?o stale >3h).

## Anti-abuso m?nimo
- Gr?tis sem cadastro pago: exigir conta Discord >= N dias e/ou cargo verificado; rate-limit por usu?rio.
- Compra sem campanha em 0 clips / episodes_missing: N?O debita (ou bloqueia a busca com aviso nomeado).
- Reembolso de cr?dito autom?tico se a consulta falhar (sem resultado entregue).

## Ordem de constru??o (80/20)
1. Publicador read-only da prateleira -> pasta de sync (manifest + atual.json). [P]
2. Bot: painel #comprar (Comprar/Buscar) + thread privada da consulta + embed/pagina??o/select. [M]
3. Ledger SQLite: cr?ditos, d?bito at?mico, lan?amento manual por tx-hash. [P/M]
4. Alertas: snapshot >3h / skipped_browser_unavailable repetido -> #bot-logs. [P]
5. Deploy: 1 container python:3.12-slim (ou systemd), restart unless-stopped, segredos em .env 600. [P]
6. Depois (volume): gateway cripto + webhook HMAC idempotente; mover tick p/ servidor s? com prova.

## Fora do MVP (YAGNI)
Reescrever monolito; Redis/Celery; Postgres; API REST; proxies; Stripe; comandos slash como UX principal;
fetcher no servidor (login headless Linux n?o provado); prometer "top 10" (payload traz 0-7 na pr?tica:
de 62 atual.json, 1 tem 10 clips e 12 t?m zero).
