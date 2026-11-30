#include <mpi.h>

#include <iostream>
#include <string>

int main(int argc, char** argv) {
    MPI_Init(&argc, &argv);

    int rank = 0;
    int size = 0;
    int name_length = 0;
    char processor_name[MPI_MAX_PROCESSOR_NAME];

    MPI_Comm_rank(MPI_COMM_WORLD, &rank);
    MPI_Comm_size(MPI_COMM_WORLD, &size);
    MPI_Get_processor_name(processor_name, &name_length);

    std::cout << "rank=" << rank
              << " size=" << size
              << " host=" << std::string(processor_name, name_length)
              << std::endl;

    MPI_Finalize();
    return 0;
}
