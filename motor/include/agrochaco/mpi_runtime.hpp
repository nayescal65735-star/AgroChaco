#ifndef AGROCHACO_MPI_RUNTIME_HPP
#define AGROCHACO_MPI_RUNTIME_HPP

#include "config.hpp"
#include <mpi.h>
#include <string>
#include <vector>

namespace agrochaco {

struct MpiNodeIdentity {
    std::vector<std::string> rankNames;
    std::vector<std::string> uniqueNames;
};

MpiNodeIdentity gatherProcessorNames(MPI_Comm comm, int rank, int processCount);

int broadcastDecision(MPI_Comm comm, int rank, int rootDecision);

bool broadcastConfiguration(
    MPI_Comm comm,
    int rank,
    SimulationConfig& config,
    std::string& error
);

}

#endif
