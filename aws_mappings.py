from project_enums import ContinentEnum, InstanceFamilyEnum, TenancyEnum, OperatingSystemEnum, ReservedUpfrontVariantEnum, ReservedTermPeriodEnum

continent_to_provider_region: dict[ContinentEnum, list[str]] = {
    ContinentEnum.NORTH_AMERICA: [
        "us-east-1",
        "us-east-2",
        "us-west-1",
        "us-west-2",
        "ca-central-1",
        "ca-west-1",
        "mx-central-1",
    ],
    ContinentEnum.SOUTH_AMERICA: [
        "sa-east-1",
    ],
    ContinentEnum.EUROPE: [
        "eu-central-1",
        "eu-central-2",
        "eu-south-1",
        "eu-south-2",
        "eu-west-1",
        "eu-west-2",
        "eu-west-3",
        "eu-north-1",
    ],
    ContinentEnum.ASIA: [
        "ap-east-1",
        "ap-east-2",
        "ap-south-1",
        "ap-south-2",
        "ap-northeast-1",
        "ap-northeast-2",
        "ap-northeast-3",
        "ap-southeast-1",
        "ap-southeast-3",
        "ap-southeast-5",
        "ap-southeast-7",
    ],
    ContinentEnum.OCEANIA: [
        "ap-southeast-2",
        "ap-southeast-4",
        "ap-southeast-6",
    ],
    ContinentEnum.AFRICA: [
        "af-south-1",
    ],
    ContinentEnum.MIDDLE_EAST: [
        "me-south-1",
        "me-central-1",
        "il-central-1",
    ],
}

continent_mapper: dict[str, ContinentEnum] = {
	provider_region: continent
	for continent, provider_regions in continent_to_provider_region.items()
	for provider_region in provider_regions
}

instance_family_mapper: dict[str, InstanceFamilyEnum] = {
	"General purpose": InstanceFamilyEnum.GENERAL_PURPOSE,
	"Compute optimized": InstanceFamilyEnum.COMPUTE_OPTIMIZED,
	"Memory optimized": InstanceFamilyEnum.MEMORY_OPTIMIZED,
	"Storage optimized": InstanceFamilyEnum.STORAGE_OPTIMIZED,
	"GPU instance": InstanceFamilyEnum.GPU_OPTIMIZED,
	"Micro instances": InstanceFamilyEnum.GENERAL_PURPOSE
}

tenancy_mapper: dict[str, TenancyEnum] = {
	"Shared": TenancyEnum.SHARED,
	"Dedicated": TenancyEnum.DEDICATED
}

operating_system_mapper: dict[str, OperatingSystemEnum] = {
	"Windows": OperatingSystemEnum.WINDOWS,
	"Linux": OperatingSystemEnum.LINUX
}

reserved_upfront_variant_mapper: dict[str, ReservedUpfrontVariantEnum] = {
	"All Upfront": ReservedUpfrontVariantEnum.ALL_UPFRONT,
	"AllUpfront": ReservedUpfrontVariantEnum.ALL_UPFRONT,
	"Partial Upfront": ReservedUpfrontVariantEnum.PARTIAL_UPFRONT,
	"PartialUpfront": ReservedUpfrontVariantEnum.PARTIAL_UPFRONT,
	"No Upfront": ReservedUpfrontVariantEnum.NO_UPFRONT,
	"NoUpfront": ReservedUpfrontVariantEnum.NO_UPFRONT,
}

reserved_term_period_mapper: dict[str, ReservedTermPeriodEnum] = {
	"1yr": ReservedTermPeriodEnum.ONE_YEAR,
	"1 yr": ReservedTermPeriodEnum.ONE_YEAR,
	"3yr": ReservedTermPeriodEnum.THREE_YEARS,
	"3 yr": ReservedTermPeriodEnum.THREE_YEARS
}
