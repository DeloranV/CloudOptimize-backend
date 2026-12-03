import project_enums
from project_enums import InstanceFamilyEnum, ContinentEnum

continent_to_azure_region: dict[ContinentEnum, list[str]] = {
    ContinentEnum.NORTH_AMERICA: [
        "eastus",
        "eastus2",
        "eastus3",          # preview / upcoming (Georgia)
        "centralus",
        "northcentralus",
        "southcentralus",
        "westcentralus",
        "westus",
        "westus2",
        "westus3",
        "canadacentral",
        "canadaeast",
        "mexicocentral",
    ],
    ContinentEnum.SOUTH_AMERICA: [
        "brazilsouth",
        "brazilsoutheast",
        "chilecentral",
    ],
    ContinentEnum.EUROPE: [
        "northeurope",
        "northeurope4",     # preview / upcoming (Denmark second region)
        "westeurope",
        "uksouth",
        "ukwest",
        "francecentral",
        "francesouth",
        "germanywestcentral",
        "germanynorth",
        "switzerlandnorth",
        "switzerlandwest",
        "norwayeast",
        "norwaywest",
        "swedencentral",
        "swedensouth",
        "polandcentral",
        "italynorth",
        "spaincentral",
        "austriaeast",
        "belgiumcentral",
        "denmarkeast",
        "finlandcentral",   # preview / upcoming (Southern Finland)
        "greececentral",    # preview / upcoming (Athens)
    ],
    ContinentEnum.ASIA: [
        "eastasia",
        "southeastasia",
        "southeastasia3",   # preview (Malaysia second region)
        "japaneast",
        "japanwest",
        "koreacentral",
        "koreasouth",
        "centralindia",
        "southindia",
        "westindia",
        "indiasouthcentral",
        "jioindiawest",
        "jioindiacentral",
        "indonesiacentral",
        "malaysiawest",
        "taiwannorth",      # preview (Taipei)
        "taiwannorthwest",  # restricted / paired with taiwannorth
        "thailandsouth",    # preview / upcoming (Bangkok)
    ],
    ContinentEnum.OCEANIA: [
        "australiaeast",
        "australiasoutheast",
        "australiacentral",
        "australiacentral2",
        "newzealandnorth",
    ],
    ContinentEnum.AFRICA: [
        "southafricanorth",
        "southafricawest",
    ],
    ContinentEnum.MIDDLE_EAST: [
        "uaenorth",
        "uaecentral",
        "qatarcentral",
        "israelcentral",
        "saudiarabiaeast",  # preview / upcoming (Dammam)
    ],
    ContinentEnum.GLOBAL: ["Global"],
}

continent_mapper: dict[str, ContinentEnum] = {
	provider_region: continent
	for continent, provider_regions in continent_to_azure_region.items()
	for provider_region in provider_regions
}

# make the first argument a .startswith(...) callable instead of the string ?
# Double characters first since the opposite would not map them
instance_family_prefix_mapping: list[tuple[str, InstanceFamilyEnum | None]] = [
    ("Standard_NV", InstanceFamilyEnum.GPU_OPTIMIZED),
    ("Standard_NG", InstanceFamilyEnum.GPU_OPTIMIZED),
    ("Standard_ND", InstanceFamilyEnum.GPU_OPTIMIZED),
    ("Standard_NC", InstanceFamilyEnum.GPU_OPTIMIZED),
    ("Standard_EC", InstanceFamilyEnum.MEMORY_OPTIMIZED),
    ("Standard_Eb", InstanceFamilyEnum.MEMORY_OPTIMIZED),
    ("Standard_FX", InstanceFamilyEnum.COMPUTE_OPTIMIZED),
    ("Standard_DC", InstanceFamilyEnum.GENERAL_PURPOSE),
    ("Standard_NP", None),  # unsupported
    ("Standard_HB", None),  # unsupported
    ("Standard_HC", None),  # unsupported
    ("Standard_HX", None),  # unsupported
    ("Standard_A", InstanceFamilyEnum.GENERAL_PURPOSE),
    ("Standard_B", InstanceFamilyEnum.GENERAL_PURPOSE),
    ("Standard_D", InstanceFamilyEnum.GENERAL_PURPOSE),
    ("Standard_F", InstanceFamilyEnum.COMPUTE_OPTIMIZED),
    ("Standard_E", InstanceFamilyEnum.MEMORY_OPTIMIZED),
    ("Standard_M", InstanceFamilyEnum.MEMORY_OPTIMIZED),
    ("Standard_L", InstanceFamilyEnum.STORAGE_OPTIMIZED),
]

def instance_family_mapper_f(name: str):
    for prefix in instance_family_prefix_mapping:
        if name.lower().startswith(prefix[0].lower()): return prefix[1]
    return None

dedicated_tenancy_sizes_set = {
    "Standard_E192is_v6",
    "Standard_E192ids_v6",
    "Standard_E104i_v5",
    "Standard_E104id_v5",
    "Standard_E104is_v5",
    "Standard_E104ids_v5",
    "Standard_E112ias_v5",
    "Standard_E112iads_v5",
    "Standard_E80is_v4",
    "Standard_E80ids_v4",
    "Standard_E96ias_v4",
    "Standard_E112ibs_v5",
    "Standard_E112ibds_v5",
    "Standard_EC96ias_v5",
    "Standard_EC96iads_v5",
    "Standard_HB120rs_v3",
    "Standard_HB176rs_v4",
    "Standard_HB368rs_v5",
    "Standard_HX176rs",
    "Standard_M832is_16_v3",
    "Standard_M832ids_16_v3",
    "Standard_M192is_v2",
    "Standard_M192ids_v2",
    "Standard_M192ims_v2",
    "Standard_M192idms_v2",
    "Standard_NC64as_T4_v3",
    "Standard_NC96ads_A100_v4",
    "Standard_NC80adis_H100_v5",
    "Standard_NC288ds_xl_RTXPRO6000BSE_v6",
    "Standard_NC288lds_xl_RTXPRO6000BSE_v6",
    "Standard_ND128isr_NDR_GB200_v6",
    "Standard_ND128isr_NDR_GB300_v6",
    "Standard_ND96isr_H100_v5",
    "Standard_ND96isr_H200_v5",
    "Standard_ND96isr_MI300X_v5",
    "Standard_NG32ads_V620_v1",
    "Standard_NG32adms_V620_v1",
    "Standard_NV72ads_A10_v5",
}

def tenancy_mapper_f(name: str):
    if name in dedicated_tenancy_sizes_set: return project_enums.TenancyEnum.DEDICATED
    return project_enums.TenancyEnum.SHARED
