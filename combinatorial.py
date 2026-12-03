import pulp as pl

import project_enums
from cloud_service_model import VirtualMachineOffer, LoadBalancerOffer
from project_enums import ProviderEnum, ContinentEnum
from optimizer_model import OptimizationInput, OptimizationOutput, VirtualMachineProposition, LoadBalancerProposition, SolutionProposition
from typing import Any
from pydantic import BaseModel

class CandidateSet(BaseModel):
    provider: ProviderEnum
    provider_region: str
    continent: ContinentEnum
    virtual_machine_offers: list[VirtualMachineOffer]
    load_balancer_offer: LoadBalancerOffer

# instead of having the build_mip_problem and the conversion functions make_problem_dict stateless, maybe better to
# encapsulate them in a class like this. Going from MongoDbModel.VirtualMachineOffer to temporary optimizer dictionary
# with just SKU + relevant numeric parameters is fine because it reduces the amount of information, but if we were
# to make the reverse-conversion in another stateless, free function, then going from temporary optimizer dictionary
# back to MongoDbModel.VirtualMachineOffer would require adding back more information. Since the free function would be
# stateless, we would need to perform DB lookup to correlate the SKU from the dict with a fully-fledged VirtualMachineOffer.
# Encapsulating this into a class allows us to use state between the function calls, so we can pass the candidate set
# as VirtualMachineOffer and save them in the state of the class. Then, during reverse-conversion, we would have the
# initial VirtualMachineOffer details available in the state of this class, without the need for DB lookup. We can do
# this by some sort of mapper attribute maybe
class CombinatorialOptimizer:
    def __init__(self, candidate_set: CandidateSet):
        self.load_balancer_offer = candidate_set.load_balancer_offer
        self.candidate_set_provider = candidate_set.provider
        self.candidate_set_provider_region = candidate_set.provider_region
        self.candidate_set_continent = candidate_set.continent
        self.optimizer_dict: dict[str, dict[str, Any]] = dict()
        self.sku_to_mongodb: dict[str, VirtualMachineOffer] = dict()

        for c in candidate_set.virtual_machine_offers:
            reserved_term_period: str = "None"
            reserved_upfront_variant: str = "None"
            if c.offer_terms[0].purchase_option == project_enums.PurchaseOptionEnum.RESERVED:
                if c.offer_terms[0].reserved_term_period:
                    reserved_term_period = c.offer_terms[0].reserved_term_period
                if c.offer_terms[0].reserved_upfront_variant:
                    reserved_upfront_variant = c.offer_terms[0].reserved_upfront_variant
            vm_optimizer_id = (f'{c.provider_sku}-{c.offer_terms[0].purchase_option}'
                               f'-{reserved_term_period}-{reserved_upfront_variant}')  # TODO after unwind there is only one term per document anyways, right ?
            self.optimizer_dict[vm_optimizer_id] = {
                "vcpu": c.virtual_machine_specs.vcpu,
                "memory_gb": c.virtual_machine_specs.memory_gb,
                "storage_gb": c.virtual_machine_specs.storage_gb,
                "gpu_count": c.virtual_machine_specs.gpu_count,
                "gpu_memory_gb": c.virtual_machine_specs.gpu_memory_gb or 0.0,
                "hourly_rate": c.offer_terms[0].hourly_rate
            }
            self.sku_to_mongodb[vm_optimizer_id] = c

    def _build_mip_problem(self, input_data: OptimizationInput) -> (list[str], dict, pl.LpProblem):
        prob = pl.LpProblem("cluster_search", pl.LpMinimize)
        candidate_skus = list(self.optimizer_dict.keys())
        candidate_variables = prob.add_variable_dicts("candidate_variables",
                                                      candidate_skus,
                                                      lowBound=0,
                                                      cat=pl.LpInteger)
        lb_rate = self.load_balancer_offer.offer_term.hourly_rate

        # Funkcja celu (4.1)
        prob += lb_rate + pl.lpSum(candidate_variables[c] *
                                   self.optimizer_dict[c]["hourly_rate"] for c in candidate_skus)

        # Ograniczenia zasobowe i budżetowe (4.2) - (4.8)
        prob += pl.lpSum(candidate_variables[c] for c in candidate_skus) >= 1,
        prob += pl.lpSum(candidate_variables[c] *
                         self.optimizer_dict[c]["vcpu"]
                         for c in candidate_skus) >= input_data.min_vcpu,
        prob += pl.lpSum(candidate_variables[c] *
                         self.optimizer_dict[c]["memory_gb"]
                         for c in candidate_skus) >= input_data.min_memory_gb,
        prob += pl.lpSum(candidate_variables[c] *
                         self.optimizer_dict[c]["storage_gb"]
                         for c in candidate_skus) >= input_data.min_storage_gb,
        prob += pl.lpSum(candidate_variables[c] *
                         self.optimizer_dict[c]["gpu_count"]
                         for c in candidate_skus) >= input_data.min_gpu_count,
        if input_data.min_gpu_memory_gb:
            prob += pl.lpSum(candidate_variables[c] *
                             self.optimizer_dict[c]["gpu_memory_gb"]
                             for c in candidate_skus) >= input_data.min_gpu_memory_gb,
        if input_data.max_hourly_budget:
            prob += lb_rate + pl.lpSum(candidate_variables[c] *
                                       self.optimizer_dict[c]["hourly_rate"]
                                       for c in candidate_skus) <= input_data.max_hourly_budget,
        return candidate_skus, candidate_variables, prob

    def _result_to_solution_proposition(self,
                                               candidate_skus: list[str],
                                               candidate_variables: dict) -> SolutionProposition:
        virtual_machine_propositions: list[VirtualMachineProposition] = list()
        for c in candidate_skus:
            raw_val = pl.value(candidate_variables[c])
            num_of_instances = int(round(raw_val)) if raw_val else 0
            if num_of_instances == 0:
                continue
            virtual_machine_offer = self.sku_to_mongodb[c]
            virtual_machine_proposition = VirtualMachineProposition(
                provider_sku=virtual_machine_offer.provider_sku,
                num_of_instances=num_of_instances,
                subtotal_hourly_rate=num_of_instances * virtual_machine_offer.offer_terms[0].hourly_rate,
                virtual_machine_specs=virtual_machine_offer.virtual_machine_specs,
                offer_term=virtual_machine_offer.offer_terms[0]
            )
            virtual_machine_propositions.append(virtual_machine_proposition)
        load_balancer_proposition = LoadBalancerProposition(
            provider_sku=self.load_balancer_offer.provider_sku,
            subtotal_hourly_rate=self.load_balancer_offer.offer_term.hourly_rate,
            load_balancer_name=self.load_balancer_offer.load_balancer_name,
            offer_term=self.load_balancer_offer.offer_term
        )
        total_hourly_rate = load_balancer_proposition.subtotal_hourly_rate
        total_hourly_rate += sum(vm.subtotal_hourly_rate for vm in virtual_machine_propositions)
        solution_proposition = SolutionProposition(
            provider=self.candidate_set_provider,
            provider_region=self.candidate_set_provider_region,
            continent=self.candidate_set_continent,
            total_hourly_rate=total_hourly_rate,
            load_balancer_proposition=load_balancer_proposition,
            virtual_machine_propositions=virtual_machine_propositions
        )
        return solution_proposition

    def findOptimalSolution(self,
                            input_data: OptimizationInput) -> SolutionProposition | None:
        candidate_skus, candidate_variables, prob = self._build_mip_problem(input_data)
        solver1 = pl.HiGHS(msg=False, threads=1, timeLimit=10.0)
        result: pl.LpSolveStats = prob.solve(solver1)
        if result.status == pl.LpSolveStatus.Infeasible:
            return None
        solution_proposition = self._result_to_solution_proposition(candidate_skus, candidate_variables)
        return solution_proposition