# Elasticsearch default keyword ignore_above
KEYWORD_MAX_LENGTH = 256
SYSTEM_CATALOG_KEY_MAX_LENGTH = 64

SYSTEM_FIELD_IDENTIFIERS = (
    "RegistrationSystem",
    "StorageSystem",
    "ArchivingSystem",
)

HIDDEN_ATTRIBUTE_IDENTIFIERS = ("InformationSystem", *SYSTEM_FIELD_IDENTIFIERS)

PREDEFINED_ATTRIBUTES = [
    {
        "identifier": "PhaseType",
        "name": "Käsittelyvaiheen tyyppi",
    },
    {
        "identifier": "ActionType",
        "name": "Toimenpiteen tyyppi",
    },
    {
        "identifier": "RecordType",
        "name": "Asiakirjan tyyppi",
    },
    {
        "identifier": "PublicityClass",
        "name": "Julkisuusluokka",
    },
    {
        "identifier": "SecurityPeriod",
        "name": "Salassapitoaika",
    },
    {
        "identifier": "SecurityReason",
        "name": "Salassapitoperuste",
    },
    {
        "identifier": "Restriction.SecurityPeriodStart",
        "name": "Salassapitoajan laskentaperuste",
    },
    {
        "identifier": "PublicityClassChange",
        "name": "Julkisuusluokan muutos",
    },
    {
        "identifier": "Restriction.ProtectionLevel",
        "name": "Suojaustaso",
    },
    {
        "identifier": "Restriction.SecurityClass",
        "name": "Turvallisuusluokka",
    },
    {
        "identifier": "PersonalData",
        "name": "Henkilötietoluonne",
    },
    {
        "identifier": "SocialSecurityNumber",
        "name": "Henkilötunnus",
    },
    {
        "identifier": "RetentionPeriod",
        "name": "Säilytysaika",
    },
    {
        "identifier": "RetentionReason",
        "name": "Säilytysajan peruste",
    },
    {
        "identifier": "RetentionPeriodStart",
        "name": "Säilytysajan laskentaperuste",
    },
    {
        "identifier": "DisposePreviousVersions",
        "name": "Asiakirjan aiempien versioiden poistaminen",
    },
    {
        "identifier": "RetentionPeriodTotal",
        "name": "Paperiasiakirjan kokonaissäilytysaika",
    },
    {
        "identifier": "RetentionPeriodOffice",
        "name": "Paperiasiakirjan säilytysaika työpisteessä",
    },
    {
        "identifier": "StorageAccountable",
        "name": "Paperiasiakirjojen säilytyksen vastuuhenkilö",
    },
    {
        "identifier": "StorageOrder",
        "name": "Paperiasiakirjojen säilytysjärjestys",
    },
    {
        "identifier": "ProtectionClass",
        "name": "Suojeluluokka",
    },
    {
        "identifier": "StorageLocation",
        "name": "Paperiasiakirjojen säilytyspaikka",
    },
    {
        "identifier": "InformationSystem",
        "name": "Tietojärjestelmä",
    },
    {
        "identifier": "RegistrationSystem",
        "name": "Rekisteröintijärjestelmä",
    },
    {
        "identifier": "StorageSystem",
        "name": "Säilytysjärjestelmä",
    },
    {
        "identifier": "ArchivingSystem",
        "name": "Arkistointijärjestelmä",
    },
    {
        "identifier": "Subject",
        "name": "Asiasana",
    },
    {
        "identifier": "Subject.Scheme",
        "name": "Käytetty Asiasanasto",
    },
    {
        "identifier": "DataGroup",
        "name": "Päätietoryhmä",
    },
    {
        "identifier": "ProcessOwner",
        "name": "Prosessin omistaja",
    },
    {
        "identifier": "CollectiveProcessIDSource",
        "name": "Kokoavan prosessitunnuksen lähde",
    },
    {
        "identifier": "ProcessStatus",
        "name": "Käsittelyprosessin tila",
    },
    {
        "identifier": "AdditionalInformation",
        "name": "Lisätietoja",
    },
    {
        "identifier": "TypeSpecifier",
        "name": "Tyypin tarkenne",
    },
]
