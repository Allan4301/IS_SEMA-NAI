"""Reference data loaded by ``manage.py seed_data``.

Wards: Nairobi City County's 85 wards, grouped by the 17 sub-counties
(constituencies). Departments and categories are a starting point for the
county-mandated services named in the proposal's scope; confirm the exact
department names with county staff during requirements gathering.
"""

WARDS = {
    "Westlands": ["Kitisuru", "Parklands/Highridge", "Karura", "Kangemi", "Mountain View"],
    "Dagoretti North": ["Kilimani", "Kawangware", "Gatina", "Kileleshwa", "Kabiro"],
    "Dagoretti South": ["Mutu-ini", "Ngando", "Riruta", "Uthiru/Ruthimitu", "Waithaka"],
    "Lang'ata": ["Karen", "Nairobi West", "Mugumo-ini", "South C", "Nyayo Highrise"],
    "Kibra": ["Laini Saba", "Lindi", "Makina", "Woodley/Kenyatta Golf Course", "Sarang'ombe"],
    "Roysambu": ["Githurai", "Kahawa West", "Zimmerman", "Roysambu", "Kahawa"],
    "Kasarani": ["Clay City", "Mwiki", "Kasarani", "Njiru", "Ruai"],
    "Ruaraka": ["Babadogo", "Utalii", "Mathare North", "Lucky Summer", "Korogocho"],
    "Embakasi South": ["Imara Daima", "Kwa Njenga", "Kwa Reuben", "Pipeline", "Kware"],
    "Embakasi North": [
        "Kariobangi North",
        "Dandora Area I",
        "Dandora Area II",
        "Dandora Area III",
        "Dandora Area IV",
    ],
    "Embakasi Central": ["Kayole North", "Kayole Central", "Kayole South", "Komarock", "Matopeni/Spring Valley"],
    "Embakasi East": ["Upper Savannah", "Lower Savannah", "Embakasi", "Utawala", "Mihango"],
    "Embakasi West": ["Umoja I", "Umoja II", "Mowlem", "Kariobangi South"],
    "Makadara": ["Maringo/Hamza", "Viwandani", "Harambee", "Makongeni"],
    "Kamukunji": ["Pumwani", "Eastleigh North", "Eastleigh South", "Airbase", "California"],
    "Starehe": ["Nairobi Central", "Ngara", "Ziwani/Kariokor", "Pangani", "Landimawe", "Nairobi South"],
    "Mathare": ["Hospital", "Mabatini", "Huruma", "Ngei", "Mlango Kubwa", "Kiamaiko"],
}

DEPARTMENTS = [
    {
        "slug": "street-lighting",
        "name": "Public Lighting",
        "description": "Street lights and floodlights (high-mast lights).",
    },
    {
        "slug": "solid-waste",
        "name": "Solid Waste Management",
        "description": "Garbage collection, illegal dumping and public litter bins.",
    },
    {
        "slug": "roads",
        "name": "Roads and Public Works",
        "description": "County roads, potholes, footpaths and road furniture.",
    },
    {
        "slug": "drainage",
        "name": "Drainage and Sewerage",
        "description": "Storm water drains, blocked culverts, flooding and sewer overflows.",
    },
]

CATEGORIES = [
    {
        "slug": "street-light",
        "name": "Street light not working",
        "name_sw": "Taa ya barabarani haiwaki",
        "department": "street-lighting",
        "keywords_en": "street light, streetlight, street lights, lamp, lamppost, lamp post, floodlight, "
        "flood light, high mast, mast light, bulb, dark, darkness, lighting, light pole, lights off",
        "keywords_sw": "taa, taa za barabarani, mlingoti, giza, haiwaki, hazitaki kuwaka, mulika, "
        "mwangaza, stima, taa imezima, taa zimezima",
    },
    {
        "slug": "garbage",
        "name": "Garbage not collected",
        "name_sw": "Taka hazijazolewa",
        "department": "solid-waste",
        "keywords_en": "garbage, rubbish, trash, waste, refuse, litter, dumpsite, dump site, dumping, "
        "bin, skip, uncollected, smell, stench, collection truck, garbage truck",
        "keywords_sw": "taka, takataka, uchafu, jaa, dampo, hazijazolewa, haijazolewa, harufu, inanuka, "
        "taka zimejaa, gari la taka, kuzoa",
    },
    {
        "slug": "pothole",
        "name": "Pothole or damaged road",
        "name_sw": "Shimo au barabara iliyoharibika",
        "department": "roads",
        "keywords_en": "pothole, potholes, road damaged, damaged road, broken road, tarmac, road surface, "
        "footpath, pavement, sidewalk, speed bump, bump, road sign, manhole cover, bridge",
        "keywords_sw": "shimo, mashimo, barabara imeharibika, barabara mbovu, lami, njia, kivuko, "
        "matuta, daraja, barabara imeharibika vibaya",
    },
    {
        "slug": "drainage",
        "name": "Blocked drain or flooding",
        "name_sw": "Mfereji umeziba au mafuriko",
        "department": "drainage",
        "keywords_en": "drain, drainage, blocked drain, culvert, flooding, flooded, flood, storm water, "
        "stagnant water, sewer, sewage, manhole, overflow, overflowing, burst",
        "keywords_sw": "mfereji, mitaro, mtaro, mafuriko, maji yamesimama, majitaka, maji taka, "
        "imeziba, zimeziba, imefurika, inavuja, choo, imepasuka",
    },
]
