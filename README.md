# Receita diária com pedidos fora de ordem

**Como corrigir a receita de ontem quando um cancelamento chega hoje?** Este laboratório de Engenharia de Dados usa Python 3.11 e SQLite para processar revisões de pedidos em lotes. Os dados são fictícios. Não há serviços externos ou bibliotecas para instalar.

## Experimento de cinco minutos

Na pasta extraída, com Python 3.11 ou superior, abra o PowerShell e rode os comandos em ordem. O banco local orders.db é criado automaticamente.

~~~powershell
python -m unittest -v
python pipeline.py data/01.csv
python pipeline.py data/02.csv
python pipeline.py data/02.csv
python pipeline.py --hours 24
~~~

| Etapa | O que observar | Receita total |
| --- | --- | --- |
| Primeiro lote | Três pedidos pagos em dois dias | R$ 255,00 |
| Segundo lote | A é cancelado. B muda de dia e de valor. C recebe uma revisão antiga e uma duplicata. | R$ 145,00 |
| Repetição | Quatro duplicatas e zero dias recalculados | R$ 145,00 |

O dia 27/11 deixa de aparecer porque já não contém pagamentos. Em 28/11 restam B (R$ 90) e C (R$ 55). Para repetir do zero, acrescente a todos os comandos de carga e consulta a opção --db com o nome de um novo banco.

## Arquitetura

~~~mermaid
flowchart LR
  A[Lote CSV] --> B[events: revisões únicas]
  B --> C[orders: estado mais recente]
  C --> D[daily: dias afetados]
  C --> E[Conciliação]
  D --> E
  E --> F[runs: métricas e estado]
~~~

**Contrato.** Cabeçalho obrigatório na ordem id, revision, day, cents, status. Cada linha representa o estado completo de um pedido. A chave é textual. A revisão é um inteiro positivo por pedido. A data comercial usa AAAA-MM-DD. Valores são inteiros não negativos em centavos de real. Os estados aceitos são paid e cancelled.

**Decisões.** A maior revisão vence independentemente da ordem de chegada. Uma revisão inédita mais antiga entra apenas no histórico. Uma repetição idêntica é ignorada. Conteúdo divergente na mesma chave e revisão rejeita o lote inteiro. Cada arquivo tem sua própria transação. O registro de falha é persistido após o rollback. As datas antiga e nova entram no recálculo quando o pedido muda de dia.

## Operação e qualidade

- Sem arquivos, o comando consulta o banco e retorna código diferente de zero quando não há execução, a última falhou, passou do prazo ou existe divergência. Use o código de saída em um agendador. Não há envio de alertas externos.
- A janela de 24 horas mede a última execução, inclusive repetições. Não mede a idade dos eventos na origem.
- Consulte [monitor.sql](monitor.sql) em um cliente SQLite para inspecionar as execuções, reconciliar os totais e rastrear pedidos. Os horários de execução usam UTC.
- As métricas read, duplicate, late e applied contam linhas. days conta datas distintas recalculadas. Uma mesma chave pode mudar mais de uma vez por lote.
- Para investigar falhas, consulte o último registro de runs, corrija o arquivo rejeitado e reprocesse. Uma correção de evento já aceito exige revisão superior.
- Oito testes cobrem carga inicial, correções, repetição, rollback, entradas inválidas, atraso, inconsistência e eventos fora de ordem. Mensagens de erro simuladas nos testes de falha são esperadas.

## Entrega contínua

O [workflow](.github/workflows/ci.yml) testa o projeto, processa os lotes, repete o segundo, verifica o monitor e gera um artefato no GitHub Actions. O pacote não contém o banco. Não há implantação em produção.

## Limites e evolução

A escrita é incremental, mas a conciliação relê todos os pedidos para obter uma referência independente. Em escala, vale comparar esse custo com a conciliação por partição e uma auditoria integral periódica. SQLite atende ao exemplo local com um escritor por vez. Uma versão distribuída poderia aplicar a mesma regra de revisão com MERGE em Delta Lake.
