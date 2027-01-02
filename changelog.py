"""Что нового в версиях SMAZ. Новые версии добавляйте В НАЧАЛО списка.

Формат: (номер версии, {язык: [(заголовок, описание), ...]}). Языки: ru, be, en.
Если перевода нет, показывается русский текст.
"""
CHANGES = [
    ("5.4.0", {
        "ru": [("Выключение компьютера после сортировки",
                "Включается в меню «Настройки». После окончания даётся 30 секунд на отмену."),
               ("Серии по времени съёмки", "Кадры с паузой больше 10 секунд не объединяются в одну серию."),
               ("Просмотр результатов", "Рядом с дублем показан лучший кадр серии. Можно вернуть все кадры вкладки одной кнопкой."),
               ("Размытые кадры без людей", "Для них появился отдельный ползунок в блоке «Кадр и серии».")],
        "en": [("Shut down after sorting", "Turn it on in the Settings menu. You have 30 seconds to cancel."),
               ("Series by capture time", "Shots more than 10 seconds apart are no longer grouped."),
               ("Review results", "The best shot of a series is shown next to a duplicate, and a tab can be restored in one click."),
               ("Blurred shots without people", "A separate slider in the Frame and bursts block.")],
    }),
    ("5.3.0", {
        "ru": [("Передача пресетов",
                "Пресет можно сохранить в файл («Файл → Экспорт пресета») и отправить другому человеку. "
                "Он откроет файл двойным щелчком или через «Файл → Импорт пресета»: пресет добавится в список "
                "и сразу применит все ваши настройки критериев.")],
        "en": [("Sharing presets",
                "A preset can be saved to a file (File > Export preset) and sent to another person. "
                "They open it by double-clicking or via File > Import preset: the preset is added to the list "
                "and applies all your criteria settings at once.")],
    }),
    ("5.2.3", {
        "ru": [("Список «Что нового» обновляется вместе с программой",
                "Раньше при обновлении из меню этот список не скачивался.")],
        "en": [("The \"What's new\" list now updates with the program",
                "Before, it was not downloaded when you updated from the menu.")],
    }),
    ("5.2.2", {
        "ru": [
            ("Исправлена ошибка при сворачивании блоков",
             "После обновления в журнале появлялась ошибка при сворачивании и отключении блока «Кадр и серии». "
             "Теперь переключатели «Лучший кадр серии» и «Отбирать кадры без людей» сворачиваются и отключаются вместе с блоком."),
        ],
        "en": [
            ("Fixed an error when collapsing blocks",
             "After the update an error appeared in the log when collapsing or switching off the \"Frame and bursts\" block. "
             "The \"Best frame of a series\" and \"Select frames without people\" switches now collapse and switch off with the block."),
        ],
    }),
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
            ("Папка «Проверить»",
             "Кадры, у которых показатель лишь чуть хуже порога, или лицо найдено только запасным способом, "
             "теперь попадают в папку «_проверить», а не в брак. В отчёте и окне просмотра указана причина сомнения."),
            ("Диагностика",
             "После сортировки в журнале и в файле smaz_diagnostics.txt видно время по этапам, "
             "какими способами найдены лица и сколько кадров проверено повторно. "
             "Если модель не загрузилась, программа сообщает какая и ничего не трогает."),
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
            ("\"Review\" folder",
             "Photos where a value is only slightly past the threshold, or the face was found only by a fallback method, "
             "now go to the \"_проверить\" folder instead of the reject folders. The reason is shown in the report and the viewer."),
            ("Diagnostics",
             "After sorting, the log and smaz_diagnostics.txt show time per stage, how faces were found "
             "and how many photos were re-checked. If a model fails to load the program says which one and changes nothing."),
            ("Easier scrolling",
             "The mouse wheel no longer changes the sorting mode or moves sliders while you scroll the window."),
            ("What's new window",
             "After an update the program shows the list of changes. You can open it again from the Help menu."),
        ],
    }),
]
