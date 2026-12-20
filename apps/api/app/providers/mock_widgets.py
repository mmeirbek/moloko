# ruff: noqa: RUF001 — a Russian sample answer, as the owner reads it
"""The mock's ``[[mock:widgets]]`` answer: one of each chat widget (services/chat_format.py),
and a broken diagram, so the E2E stack shows how the web chat draws them."""

WIDGETS = """## Как устроен бюджет

> [!NOTE]
> Заметка: цифры за ноябрь.

> [!TIP]
> Совет: откладывайте сразу после зарплаты.

> [!WARNING]
> Важно: аренда растёт с января.

> [!CAUTION]
> Осторожно: кредитка без льготного периода.

```stats
412 000 ₸ | доход за месяц
38 % | уходит на жильё
3,2 мес. | подушка безопасности
```

```mermaid
flowchart LR
  A["Зарплата"] --> B{"Больше 300 000?"}
  B -->|"да"| C["Откладываем 20 %"]
  B -->|"нет"| D["Откладываем 10 %"]
  C --> E["Подушка"]
  D --> E
```

```mermaid
xychart-beta
  title "Расходы по месяцам"
  x-axis ["Сен", "Окт", "Ноя"]
  y-axis "тыс. ₸" 0 --> 400
  bar [310, 290, 345]
  line [310, 290, 345]
```

```mermaid
pie title "Куда уходят деньги"
  "Жильё" : 38
  "Еда" : 24
  "Транспорт" : 12
  "Остальное" : 26
```

```mermaid
flowchart LR
  A --> ((((
```
"""
