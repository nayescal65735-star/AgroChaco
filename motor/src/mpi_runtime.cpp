#include "agrochaco/mpi_runtime.hpp"
#include "agrochaco/json_serializer.hpp"
#include <algorithm>
#include <cstring>
#include <set>
#include <stdexcept>
#include <string>

namespace agrochaco {

static void checkMpiCall(int code, const char* operation) {
    if (code != MPI_SUCCESS) {
        throw std::runtime_error(std::string("Fallo MPI en ") + operation);
    }
}

MpiNodeIdentity gatherProcessorNames(MPI_Comm comm, int rank, int processCount) {
    (void)rank;

    int commSize = 0;
    checkMpiCall(MPI_Comm_size(comm, &commSize), "MPI_Comm_size(processor names)");
    if (commSize != processCount) {
        throw std::runtime_error("El tamaño observado del communicator no coincide con los procesos declarados");
    }

    char processorName[MPI_MAX_PROCESSOR_NAME]{};
    int nameLength = 0;
    checkMpiCall(MPI_Get_processor_name(processorName, &nameLength), "MPI_Get_processor_name");
    if (nameLength <= 0 || nameLength >= MPI_MAX_PROCESSOR_NAME) {
        throw std::runtime_error("MPI_Get_processor_name devolvió un nombre inválido");
    }

    std::vector<char> local(MPI_MAX_PROCESSOR_NAME, '\0');
    std::memcpy(local.data(), processorName, static_cast<size_t>(nameLength));

    std::vector<char> gathered(static_cast<size_t>(commSize) * MPI_MAX_PROCESSOR_NAME, '\0');
    checkMpiCall(
        MPI_Allgather(
            local.data(), MPI_MAX_PROCESSOR_NAME, MPI_CHAR,
            gathered.data(), MPI_MAX_PROCESSOR_NAME, MPI_CHAR, comm
        ),
        "MPI_Allgather(processor names)"
    );

    MpiNodeIdentity identity;
    identity.rankNames.reserve(static_cast<size_t>(commSize));
    for (int i = 0; i < commSize; ++i) {
        const char* inicio = gathered.data() + static_cast<size_t>(i) * MPI_MAX_PROCESSOR_NAME;
        std::string nombre(inicio);
        nombre.erase(nombre.find_last_not_of(" \t\r\n") + 1);
        if (nombre.empty()) {
            throw std::runtime_error("Uno de los ranks no informó nombre de procesador");
        }
        identity.rankNames.push_back(nombre);
    }

    std::set<std::string> unicos(identity.rankNames.begin(), identity.rankNames.end());
    identity.uniqueNames.assign(unicos.begin(), unicos.end());
    return identity;
}

int broadcastDecision(MPI_Comm comm, int rank, int rootDecision) {
    int decision = (rank == 0) ? rootDecision : 0;
    checkMpiCall(MPI_Bcast(&decision, 1, MPI_INT, 0, comm), "MPI_Bcast(decision)");
    return decision;
}

bool broadcastConfiguration(
    MPI_Comm comm,
    int rank,
    SimulationConfig& config,
    std::string& error
) {
    std::string payload;
    if (rank == 0) {
        try {
            payload = JsonSerializer::serializeConfig(config);
        } catch (const std::exception& e) {
            error = e.what();
        }
    }

    int localOk = error.empty() ? 1 : 0;
    int globalOk = 1;
    checkMpiCall(
        MPI_Allreduce(&localOk, &globalOk, 1, MPI_INT, MPI_MIN, comm),
        "MPI_Allreduce(config serialization)"
    );
    if (globalOk == 0) {
        if (rank == 0 && error.empty()) {
            error = "No fue posible serializar la configuración del proceso maestro.";
        }
        return false;
    }

    int length = static_cast<int>(payload.size());
    checkMpiCall(MPI_Bcast(&length, 1, MPI_INT, 0, comm), "MPI_Bcast(config length)");

    if (rank != 0) {
        payload.resize(static_cast<size_t>(length));
    }
    checkMpiCall(
        MPI_Bcast(&payload[0], length, MPI_CHAR, 0, comm),
        "MPI_Bcast(config payload)"
    );

    try {
        if (rank != 0) {
            config = ConfigLoader::loadFromString(payload);
        }
    } catch (const std::exception& e) {
        error = e.what();
    }

    localOk = error.empty() ? 1 : 0;
    checkMpiCall(
        MPI_Allreduce(&localOk, &globalOk, 1, MPI_INT, MPI_MIN, comm),
        "MPI_Allreduce(config parse)"
    );
    return globalOk != 0;
}

}
