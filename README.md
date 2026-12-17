# Bitcoin On-Chain v0.5.4

## Alterações
- Overview: Bottom Score fica verde quando >80; abaixo ou igual a 80 mantém a cor normal.
- Overview: Top Score fica vermelho quando >80; abaixo ou igual a 80 mantém a cor normal.
- Overview: Risk Metric segue o esquema do painel:
  - 0–20 Very Low: verde
  - 20–40 Low: verde claro
  - 40–60 Moderate: amarelo
  - 60–80 High: laranja
  - 80–100 Extreme: vermelho
- As regras de cor são aplicadas apenas aos cartões da aba Overview.
- Global Asset Rank: mantida AssetMarketCap como fonte primária e adicionada uma tentativa de fallback para a tabela mista global da CoinVictor. Só aceita linhas identificadas como Bitcoin e não usa o ranking cripto como substituto.

## Instalação
```bash
python -m pip install -r requirements.txt
streamlit run app.py
```

## Validação
Compilação Python e auditoria estática realizadas. A posição global depende de uma das tabelas públicas estar acessível e manter a estrutura legível; quando nenhuma fonte responder, o cartão permanece N/D em vez de mostrar uma posição sem validação.
