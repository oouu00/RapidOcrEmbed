#include "TableNet.h"
#include <algorithm>
#include <fstream>
#include <iostream>
#include <iterator>
#include <stdexcept>

static void require(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}

int main(int argc, char** argv) {
    try {
        require(argc == 3, "Usage: table_lifetime model.onnx dictionary.txt");
        std::ifstream file(argv[1], std::ios::binary);
        std::vector<unsigned char> bytes{std::istreambuf_iterator<char>(file), {}};
        require(!bytes.empty(), "Missing table model");
        TableNet net;
        bool rejected = false;
        const unsigned char invalid[] = {0, 1, 2, 3};
        try { net.initModel(invalid, sizeof(invalid)); }
        catch (const std::exception&) { rejected = true; }
        require(rejected, "Invalid model was accepted before initialization");
        net.loadDict(argv[2]);
        const cv::Mat input(128, 256, CV_8UC3, cv::Scalar(255, 255, 255));
        net.initModel(std::string(argv[1]));
        const auto expected = net.recognize(input, 0, 1024);
        require(!expected.htmlStructure.empty(), "Table inference returned no structure");
        auto check = [&] {
            const auto actual = net.recognize(input, 0, 1024);
            require(actual.htmlStructure == expected.htmlStructure &&
                    actual.structureScore == expected.structureScore &&
                    actual.cellBoxes == expected.cellBoxes, "Table session changed after reload/failure");
        };
        for (int i = 0; i < 3; ++i) {
            {
                std::vector<unsigned char> temporary(bytes.size() + 1);
                std::copy(bytes.begin(), bytes.end(), temporary.begin() + 1);
                net.initModel(temporary.data() + 1, bytes.size());
                std::fill(temporary.begin(), temporary.end(), 0xA5);
            }
            check(); // The caller's model buffer has already been destroyed.
            rejected = false;
            try { net.initModel(invalid, sizeof(invalid)); }
            catch (const std::exception&) { rejected = true; }
            require(rejected, "Invalid in-memory model was accepted");
            check();
            rejected = false;
            try { net.initModel(nullptr, 16); }
            catch (const std::exception&) { rejected = true; }
            require(rejected, "Null model was accepted");
            check();
            rejected = false;
            try { net.initModel(invalid, 0); }
            catch (const std::exception&) { rejected = true; }
            require(rejected, "Zero-sized model was accepted");
            check();
            rejected = false;
            try { net.initModel(std::string(argv[1]) + ".missing"); }
            catch (const std::exception&) { rejected = true; }
            require(rejected, "Missing file model was accepted");
            check();
            net.initModel(std::string(argv[1]));
            check();
        }
        std::cout << "PASS: table reload, caller buffer lifetime and failed-load rollback\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
