from collections.abc import Callable
from enum import Enum
from dataclasses import dataclass, field
from datetime import datetime

from svoz_exceptions import SvozException
from streets import *
from utils import date_range


REGULAR_SCHEDULE_YEARS = {2025, 2026, 2027}
BIO_COLLECTION_WEEK_RULES = {
    2025: {"parity": "odd", "excluded_weeks": {1, 3, 7, 51, 53}},
    # Municipal calendars mark December 7/9/10 (week 50) as the final BIO round.
    2026: {"parity": "even", "excluded_weeks": {1, 2, 6, 52}},
    # Audited against resources/2027/litovel_kalendar_svozu_2027_*.pdf.
    2027: {"parity": "odd", "excluded_weeks": {1, 5, 51, 53}},
}


class WasteType(Enum):
    SMES = ("Směsný odpad", "generic")
    PLAST = ("Plast", "plastics")
    PAPIR = ("Papír", "paper")
    BIO = ("Bioodpad", "bio")

    def __init__(self, label: str, key: str):
        self.label = label
        self.key = key

@dataclass(frozen=True)
class CollectionEvent:
    date: datetime
    waste_type: WasteType
    is_override: bool = False
    exception: SvozException | None = field(default=None, compare=False)

class LokaceSvozu:
    """
    Reprezentuje konkrétní seznam lokaci a predikát, který udává, kdy v daném místě probíhá svoz

    Args:
        predicate (Callable[datetime, bool): Pokud je predikát vyhodnocen na true, svoz v dané oblasti pro dané datum probíhá
        locations (list[str]): Seznam lokací ve kterých svoz probíhá, pokud je predicate vyhodnocen na true
        excluded_dates (list[datetime]): Dny bez svozu v základním ročním kalendáři.
        included_dates (list[datetime]): Další dny svozu v základním ročním kalendáři.
        event_exceptions (dict[datetime, SvozException]): Metadata výjimky pro
            jednotlivá přidaná data svozu
    """

    def __init__(
        self,
        predicate: Callable[[datetime], bool],
        locations: list[str],
        waste_type: WasteType,
        excluded_dates: list[datetime] | None = None,
        included_dates: list[datetime] | None = None,
        event_exceptions: dict[datetime, SvozException] | None = None,
    ):
        self.predicate = predicate
        self.locations = locations
        self.excluded_dates = set(excluded_dates or [])
        self.included_dates = set(included_dates or [])
        self.event_exceptions = event_exceptions or {}
        self.waste_type = waste_type
        self._events_cache = {}

    def _is_date_active(self, date: datetime) -> bool:
        if date in self.included_dates:
            return True

        if date in self.excluded_dates:
            return False

        return self.predicate(date)

    def is_collection_happening(self, date: datetime, street: str) -> bool:
        """
        Probiha svoz na street v danem date?
        """
        return street in self.locations and self._is_date_active(date)


    def get_events(
        self,
        date_start: datetime,
        date_end: datetime
    ) -> dict[str, list[CollectionEvent]]:
        """
        Ziska vsechna data jako jednotlive udalosti pro dane datum
        """

        cache_key = (date_start, date_end)
        if cache_key in self._events_cache:
            return self._events_cache[cache_key]

        events: dict[str, list[CollectionEvent]] = {}

        for date in date_range(date_start, date_end):
            is_date_active = self._is_date_active(date)

            if not is_date_active:
                continue

            for street in self.locations:
                exception = self.event_exceptions.get(date)
                is_override = exception is not None
                events.setdefault(street, []).append(
                    CollectionEvent(
                        date,
                        self.waste_type,
                        is_override,
                        exception,
                    )
                )

        self._events_cache[cache_key] = events
        return events


lokace_svozu_plast = [
    #POZOR! kazdy prvni lichy a sudy tyden v mesici, ne kazdy sudy a lichy tyden jak rika letak s odpady! Barevna kolecka v letaku jsou OK.
    LokaceSvozu(lambda date: week(date) % 4 == 3 and date.weekday() == 0, [location for location in litovel_lokace_plast_0 if location not in {'Pavlínka', 'Strouhalova'}], WasteType.PLAST),
    LokaceSvozu(lambda date: week(date) % 4 == 3 and date.weekday() == 0, ['Pavlínka'], WasteType.PLAST),
    LokaceSvozu(lambda date: date.year == 2027 and week(date) % 4 == 3 and date.weekday() == 0,
                ['Strouhalova'], WasteType.PLAST),
    LokaceSvozu(lambda date: week(date) % 4 == 2 and date.weekday() == 0, litovel_lokace_plast_1, WasteType.PLAST),
    #zacatek treti tyden v roce v pondeli, kazdy ctvrty tyden
    LokaceSvozu(lambda date: week(date) % 4 == 3 and date.weekday() == 0, 
                                ['Březové', 'Nasobůrky', 'Víska', 'Rozvadovice', 'Unčovice'], WasteType.PLAST),
    # Baseline January dates printed in the municipal Chořelice calendar 2027.
    LokaceSvozu(lambda date: week(date) % 4 == 3 and date.weekday() == 0,
                ['Chořelice'], WasteType.PLAST,
                excluded_dates=[datetime(2027, 1, 18)], included_dates=[datetime(2027, 1, 25)]),
    #zacatek druhy tyden v roce v pondeli, kazdy ctvrty tyden
    LokaceSvozu(lambda date: week(date) % 4 == 2 and date.weekday() == 4,
                                ['Savín', 'Nová Ves', 'Chudobín', 'Tři Dvory', 'Myslechovice'], WasteType.PLAST),
]

lokace_svozu_papir = [
    #kazdy ctvrty tyden v cele Litovli
    LokaceSvozu(lambda date: week(date) % 4 == 0 and date.weekday() == 0, [street for street in all_streets['Litovel'] if street != 'Strouhalova'], WasteType.PAPIR),
    LokaceSvozu(lambda date: date.year == 2027 and week(date) % 4 == 0 and date.weekday() == 0,
                ['Strouhalova'], WasteType.PAPIR),
    #zacatek paty tyden v roce v pondeli, kazdy paty tyden
    # These municipal calendars start paper collection on February 1 in 2027.
    LokaceSvozu(lambda date: week(date) % 4 == 1 and date.weekday() == 0, ['Březové'], WasteType.PAPIR,
                excluded_dates=[datetime(2027, 1, 4)]),
    LokaceSvozu(lambda date: week(date) % 4 == 1 and date.weekday() == 0, ['Chořelice'], WasteType.PAPIR,
                excluded_dates=[datetime(2027, 1, 4)]),
    LokaceSvozu(lambda date: week(date) % 4 == 1 and date.weekday() == 0, ['Nasobůrky', 'Víska'], WasteType.PAPIR,
                excluded_dates=[datetime(2027, 1, 4)]),
    LokaceSvozu(lambda date: week(date) % 4 == 1 and date.weekday() == 0, ['Rozvadovice'], WasteType.PAPIR,
                excluded_dates=[datetime(2027, 1, 4)]),
    LokaceSvozu(lambda date: week(date) % 4 == 0 and date.weekday() == 4, ['Savín', 'Nová Ves', 'Chudobín', 'Tři Dvory', 'Myslechovice'], WasteType.PAPIR),
    LokaceSvozu(lambda date: week(date) % 4 == 1 and date.weekday() == 0, ['Unčovice'], WasteType.PAPIR,
                excluded_dates=[datetime(2027, 1, 4)])
]

lokace_svozu_smes = [
    LokaceSvozu(lambda date: week(date) % 2 == 0 and date.weekday() == 0, litovel_lokace_smes_1, WasteType.SMES),
    LokaceSvozu(lambda date: week(date) % 2 == 0 and date.weekday() == 3, litovel_lokace_smes_5, WasteType.SMES),
    LokaceSvozu(lambda date: week(date) % 2 != 0 and date.weekday() == 0, litovel_lokace_smes_0, WasteType.SMES),
    LokaceSvozu(lambda date: week(date) % 2 != 0 and date.weekday() == 1, litovel_lokace_smes_2, WasteType.SMES),
    LokaceSvozu(lambda date: week(date) % 2 != 0 and date.weekday() == 2, litovel_lokace_smes_3, WasteType.SMES),
    LokaceSvozu(lambda date: week(date) % 2 != 0 and date.weekday() == 3, [street for street in litovel_lokace_smes_4 if street != 'Strouhalova'], WasteType.SMES),
    LokaceSvozu(lambda date: date.year == 2027 and week(date) % 2 != 0 and date.weekday() == 3,
                ['Strouhalova'], WasteType.SMES),
    LokaceSvozu(lambda date: week(date) % 2 != 0 and date.weekday() == 1, ['Březové'], WasteType.SMES),
    LokaceSvozu(lambda date: week(date) % 2 != 0 and date.weekday() == 0, ['Chořelice'], WasteType.SMES,
                excluded_dates=[datetime(2027, 1, 18)], included_dates=[datetime(2027, 1, 25)]),
    LokaceSvozu(lambda date: week(date) % 2 != 0 and date.weekday() == 4, ['Myslechovice'], WasteType.SMES,
                excluded_dates=[datetime(2027, 1, 1)]),
    LokaceSvozu(lambda date: week(date) % 2 != 0 and date.weekday() == 4, ['Nasobůrky', 'Víska'], WasteType.SMES,
                excluded_dates=[datetime(2027, 1, 1)]),
    LokaceSvozu(lambda date: week(date) % 2 != 0 and date.weekday() == 0, ['Rozvadovice'], WasteType.SMES),
    LokaceSvozu(lambda date: week(date) % 2 != 0 and date.weekday() == 2, ['Savín', 'Nová Ves', 'Chudobín'], WasteType.SMES),
    LokaceSvozu(lambda date: week(date) % 2 != 0 and date.weekday() == 2, ['Tři Dvory'], WasteType.SMES),
    LokaceSvozu(lambda date: week(date) % 2 != 0 and date.weekday() == 1, ['Unčovice'], WasteType.SMES),
    LokaceSvozu(lambda date: False, ['Dukelská'], WasteType.SMES)
]

lokace_svozu_bio = [
    LokaceSvozu(lambda date: is_bio_collection_week(date) and date.weekday() == 3, [street for street in litovel_lokace_bio_0 if street != 'Strouhalova'], WasteType.BIO),
    LokaceSvozu(lambda date: date.year == 2027 and is_bio_collection_week(date) and date.weekday() == 3,
                ['Strouhalova'], WasteType.BIO),
    LokaceSvozu(lambda date: is_bio_collection_week(date) and date.weekday() == 2, litovel_lokace_bio_1, WasteType.BIO),
    LokaceSvozu(lambda date: is_bio_collection_week(date) and date.weekday() == 3, ['Březové'], WasteType.BIO),
    LokaceSvozu(lambda date: is_bio_collection_week(date) and date.weekday() == 3, ['Rozvadovice'], WasteType.BIO),
    LokaceSvozu(lambda date: is_bio_collection_week(date) and date.weekday() == 3, ['Tři Dvory'], WasteType.BIO),
    LokaceSvozu(lambda date: is_bio_collection_week(date) and date.weekday() == 0, ['Nasobůrky', 'Víska'], WasteType.BIO),
    LokaceSvozu(lambda date: is_bio_collection_week(date) and date.weekday() == 0, ['Chořelice'], WasteType.BIO,
                excluded_dates=[datetime(2027, 1, 18)], included_dates=[datetime(2027, 1, 25)]),
    LokaceSvozu(lambda date: is_bio_collection_week(date) and date.weekday() == 0, ['Myslechovice'], WasteType.BIO),
    LokaceSvozu(lambda date: is_bio_collection_week(date) and date.weekday() == 0, ['Savín', 'Nová Ves', 'Chudobín'], WasteType.BIO),
    LokaceSvozu(lambda date: is_bio_collection_week(date) and date.weekday() == 0, ['Unčovice'], WasteType.BIO)
]


def week(date: datetime) -> int:
    return date.isocalendar().week

def is_bio_collection_week(date: datetime) -> bool:
    #nektera data v lednu, unoru a prosinci svoz neprobiha
    #returns true if bio waste is not collected in given week, false otherwise
    #week 1 is the week with first Thursday
    rule = BIO_COLLECTION_WEEK_RULES.get(date.year)
    if rule is None:
        return False
    expected_parity = 0 if rule["parity"] == "even" else 1
    return week(date) % 2 == expected_parity and week(date) not in rule["excluded_weeks"]


def validate_regular_schedule_years(years) -> None:
    unsupported = set(years) - REGULAR_SCHEDULE_YEARS
    missing_bio_rules = set(years) - set(BIO_COLLECTION_WEEK_RULES)
    if unsupported or missing_bio_rules:
        problems = []
        if unsupported:
            problems.append(f"regular schedule not audited for {sorted(unsupported)}")
        if missing_bio_rules:
            problems.append(f"bio week rules missing for {sorted(missing_bio_rules)}")
        raise ValueError("; ".join(problems))
