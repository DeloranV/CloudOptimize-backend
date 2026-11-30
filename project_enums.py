from enum import StrEnum

# TODO mapping functions or something for AWS Azure fields

class ProviderEnum(StrEnum):
	AWS = "AWS"
	Azure = "Azure"

class ContinentEnum(StrEnum):
	GLOBAL = "Global"
	NORTH_AMERICA = "NorthAmerica"
	SOUTH_AMERICA = "SouthAmerica"
	EUROPE = "Europe"
	ASIA = "Asia"
	OCEANIA = "Oceania"
	AFRICA = "Africa"
	MIDDLE_EAST = "MiddleEast"

class InstanceFamilyEnum(StrEnum):
	GENERAL_PURPOSE = "GeneralPurpose"
	COMPUTE_OPTIMIZED = "ComputeOptimized"
	MEMORY_OPTIMIZED = "MemoryOptimized"
	STORAGE_OPTIMIZED = "StorageOptimized"
	GPU_OPTIMIZED = "GpuOptimized"

class ServiceTypeEnum(StrEnum):
	VIRTUAL_MACHINE = "VirtualMachine"
	LOAD_BALANCER = "LoadBalancer"

class TenancyEnum(StrEnum):
	SHARED = "Shared"
	DEDICATED = "Dedicated"

class OperatingSystemEnum(StrEnum):
	WINDOWS = "Windows"
	LINUX = "Linux"

class PurchaseOptionEnum(StrEnum):
	ON_DEMAND = "OnDemand"
	RESERVED = "Reserved"

class ReservedUpfrontVariantEnum(StrEnum):
	ALL_UPFRONT = "AllUpfront"
	PARTIAL_UPFRONT = "PartialUpfront"
	NO_UPFRONT = "NoUpfront"

# TODO the string mappers should be case-independent

class ReservedTermPeriodEnum(StrEnum):
	ONE_YEAR = "1yr"
	THREE_YEARS = "3yrs"
