/**
 * Russian names for the openings lichess and chess.com send in English ("Sicilian Defense: Najdorf
 * Variation" → «Сицилианская защита: вариант Найдорфа»). The family is mapped; a variation is
 * translated when it is a known one, otherwise it keeps its original name.
 */
const FAMILIES: Record<string, string> = {
  "Sicilian Defense": "Сицилианская защита",
  "French Defense": "Французская защита",
  "Caro-Kann Defense": "Защита Каро — Канн",
  "Italian Game": "Итальянская партия",
  "Giuoco Piano": "Итальянская партия",
  "Ruy Lopez": "Испанская партия",
  "Spanish Game": "Испанская партия",
  "Scotch Game": "Шотландская партия",
  "Russian Game": "Русская партия",
  "Petrov's Defense": "Русская партия",
  "Philidor Defense": "Защита Филидора",
  "Vienna Game": "Венская партия",
  "Four Knights Game": "Партия четырёх коней",
  "Three Knights Opening": "Партия трёх коней",
  "Two Knights Defense": "Защита двух коней",
  "King's Gambit": "Королевский гамбит",
  "Evans Gambit": "Гамбит Эванса",
  "Danish Gambit": "Датский гамбит",
  "Latvian Gambit": "Латышский гамбит",
  "Ponziani Opening": "Дебют Понциани",
  "Bishop's Opening": "Дебют слона",
  "Center Game": "Центральный дебют",
  "King's Pawn Game": "Дебют королевской пешки",
  "King's Pawn Opening": "Дебют королевской пешки",
  "Queen's Pawn Game": "Дебют ферзевой пешки",
  "Queen's Pawn Opening": "Дебют ферзевой пешки",
  "Queen's Gambit": "Ферзевый гамбит",
  "Queen's Gambit Accepted": "Принятый ферзевый гамбит",
  "Queen's Gambit Declined": "Отказанный ферзевый гамбит",
  "Slav Defense": "Славянская защита",
  "Semi-Slav Defense": "Полуславянская защита",
  "King's Indian Defense": "Староиндийская защита",
  "King's Indian Attack": "Староиндийское начало",
  "Queen's Indian Defense": "Новоиндийская защита",
  "Nimzo-Indian Defense": "Защита Нимцовича",
  "Bogo-Indian Defense": "Защита Боголюбова",
  "Indian Defense": "Индийская защита",
  "Indian Game": "Индийская защита",
  "Grünfeld Defense": "Защита Грюнфельда",
  "Gruenfeld Defense": "Защита Грюнфельда",
  "Benoni Defense": "Защита Бенони",
  "Modern Benoni": "Современная защита Бенони",
  "Benko Gambit": "Волжский гамбит",
  "Budapest Defense": "Будапештский гамбит",
  "Dutch Defense": "Голландская защита",
  "Catalan Opening": "Каталонское начало",
  "English Opening": "Английское начало",
  "Réti Opening": "Дебют Рети",
  "Reti Opening": "Дебют Рети",
  "Zukertort Opening": "Дебют Цукерторта",
  "London System": "Лондонская система",
  "Colle System": "Система Колле",
  "Trompowsky Attack": "Атака Тромповского",
  "Bird Opening": "Дебют Берда",
  "Polish Opening": "Польский дебют",
  "Hungarian Opening": "Венгерский дебют",
  "Nimzo-Larsen Attack": "Дебют Нимцовича — Ларсена",
  "Scandinavian Defense": "Скандинавская защита",
  "Pirc Defense": "Защита Пирца",
  "Modern Defense": "Современная защита",
  "Alekhine Defense": "Защита Алехина",
  "Owen Defense": "Защита Оуэна",
  "Englund Gambit": "Гамбит Энглунда",
};

const VARIATIONS: Record<string, string> = {
  "Main Line": "основной вариант",
  "Exchange Variation": "разменный вариант",
  "Advance Variation": "система продвижения",
  "Classical Variation": "классический вариант",
  "Closed Variation": "закрытый вариант",
  "Open Variation": "открытый вариант",
  "Najdorf Variation": "вариант Найдорфа",
  "Dragon Variation": "вариант дракона",
  "Accelerated Dragon": "ускоренный дракон",
  "Alapin Variation": "вариант Алапина",
  "Smith-Morra Gambit": "гамбит Смита — Морры",
  "Winawer Variation": "вариант Винавера",
  "Tarrasch Variation": "вариант Тарраша",
  "Berlin Defense": "берлинская защита",
  "Morphy Defense": "защита Морфи",
  "Two Knights Defense": "защита двух коней",
  "Fried Liver Attack": "атака «жареной печёнки»",
  "Panov Attack": "атака Панова",
  "Fianchetto Variation": "вариант с фианкетто",
};

export function openingName(name: string | null | undefined, locale: string): string {
  if (!name || locale !== "ru") return name ?? "";
  const [family = "", ...rest] = name.split(":");
  const tail = rest.join(":").trim();
  const ru = FAMILIES[family.trim()];
  if (!ru) return name;
  if (!tail) return ru;
  const parts = tail.split(",").map((p) => VARIATIONS[p.trim()] ?? p.trim());
  return `${ru}: ${parts.join(", ")}`;
}
