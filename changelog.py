"""Что нового в версиях SMAZ. Новые версии добавляйте В НАЧАЛО списка.

Формат: (номер версии, {язык: [(заголовок, описание), ...]}). Языки: ru, be, en.
Если перевода нет, показывается русский текст.
"""
CHANGES = [
    ("5.2.0", {
        "ru": [
            ("Метки для Capture One",
             "Новый способ сортировки: оценки и цветные метки записываются в XMP-файлы рядом с RAW, "
             "а файлы остаются на месте. В Capture One выберите «Изображение → Загрузить метаданные» "
             "или включите автосинхронизацию XMP в настройках."),
            ("Раскладка по ходу анализа",
             "Файлы теперь раскладываются по папкам во время анализа, а не после него. "
             "В журнале видно, когда идёт раскладка и когда работа закончена."),
            ("Точнее поиск лиц",
             "Если лицо не найдено, программа пробует ещё несколько способов: мягкий порог, крупное лицо "
             "и повёрнутый кадр. Кадры с людьми реже попадают в «без людей»."),
            ("Меньше ложных «закрытых глаз»",
             "При широкой улыбке и взгляде вниз порог закрытых глаз повышается. В отчёт добавлена колонка "
             "«резкость глаз»."),
            ("Быстрее перенос файлов",
             "Поиск парных XMP и JPEG и запись журнала отката больше не замедляют работу на больших папках."),
            ("Удобнее прокрутка",
             "Колесо мыши больше не переключает режим сортировки и не двигает ползунки при прокрутке окна."),
            ("Окно «Что нового»",
             "После обновления программа показывает список изменений. Его можно открыть снова в меню «Справка»."),
        ],
        "en": [
            ("Capture One labels",
             "A new sorting mode: ratings and colour labels are written to XMP files next to the RAW files, "
             "and the files stay where they are. In Capture One choose Image > Load Metadata, "
             "or turn on XMP auto sync in Preferences."),
            ("Sorting while analysing",
             "Files are now moved into folders during the analysis, not after it. "
             "The log shows when files are being moved and when the work is done."),
            ("Better face search",
             "When no face is found, the program tries more ways: a softer threshold, a large face "
             "and a rotated frame. Photos with people land in \"no people\" less often."),
            ("Fewer false \"closed eyes\"",
             "With a wide smile or a downward look the closed-eyes threshold is raised. "
             "The report has a new \"eye sharpness\" column."),
            ("Faster file moving",
             "Finding paired XMP and JPEG files and writing the undo journal no longer slow down large folders."),
            ("Easier scrolling",
             "The mouse wheel no longer changes the sorting mode or moves sliders while you scroll the window."),
            ("What's new window",
             "After an update the program shows the list of changes. You can open it again from the Help menu."),
        ],
    }),
]
