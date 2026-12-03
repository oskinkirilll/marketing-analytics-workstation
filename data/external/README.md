# Внешний набор данных для эксперимента DL

Для обучения модели отклика используется официальный набор **Bank Marketing** из UCI Machine Learning Repository, dataset ID 222.

- Описание: https://archive.ics.uci.edu/dataset/222/bank+marketing
- Прямая ссылка на архив: https://archive.ics.uci.edu/static/public/222/bank+marketing.zip
- DOI набора: `10.24432/C5K306`
- Публикация: Moro, S., Rita, P., Cortez, P. (2014). *A Data-Driven Approach to Predict the Success of Bank Telemarketing*. Decision Support Systems.
- Лицензия набора по карточке UCI: Creative Commons Attribution 4.0 International (CC BY 4.0).
- Используемый файл: `bank-full.csv` (45 211 наблюдений, 16 исходных признаков и целевой столбец `y`).

## Загрузка

Из корня проекта выполните:

```powershell
python scripts/download_bank_marketing.py
```

Файл будет сохранён в `data/external/bank-full.csv`, рядом появится `bank-full.metadata.json` с количеством строк и SHA-256. Оригинальная структура данных и значения целевой переменной сохраняются.

## Атрибуция

Moro, S., Rita, P., & Cortez, P. (2014). Bank Marketing [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5K306.

Набор описывает телефонные маркетинговые кампании португальского банковского учреждения. Он используется как открытый исследовательский benchmark для задачи прогнозирования отклика на предложение, а не как реальные данные организации пользователя.
