FROM klee/klee:3.0
USER root

RUN wget -qO - https://apt.kitware.com/keys/kitware-archive-latest.asc | sudo apt-key add -
RUN sudo apt-get update

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        clang-13 llvm-13-dev llvm-13 \
        build-essential autoconf automake libtool \
        bison flex wget xz-utils tar python3 python3-pip \
        libdb-dev libxml2-dev libncurses-dev libreadline-dev && \
    ln -sf $(which clang-13) /usr/local/bin/clang && \
    ln -sf $(which clang++-13) /usr/local/bin/clang++ && \
    rm -rf /var/lib/apt/lists/*

RUN pip3 install --no-cache-dir wllvm psycopg2-binary pygments pandas streamlit

ENV LLVM_COMPILER=clang \
    LLVM_CC_NAME=clang-13 \
    LLVM_CXX_NAME=clang++-13 \
    CC=wllvm \
    CXX=wllvm++ \
    AR=llvm-ar \
    RANLIB=llvm-ranlib \
    WLLVM_OUTPUT=bitcode

RUN mkdir -p /build && \
    cd /build && \
    wget -q https://ftp.gnu.org/gnu/gnucobol/gnucobol-3.2.tar.xz && \
    tar -xf gnucobol-3.2.tar.xz

RUN mkdir -p /opt/llvm-libs && \
    cd /build && \
    wget -qO- https://gmplib.org/download/gmp/gmp-6.3.0.tar.xz \
      | tar -xJ && \
    cd gmp-6.3.0 && \
    ./configure \
      --disable-shared --enable-static --enable-cxx \
      --disable-assembly --with-pic && \
    make -j$(nproc) && \
    make install && \
    extract-bc -b -o /opt/llvm-libs/libgmp.bc  /usr/local/lib/libgmp.a && \
    extract-bc -b -o /opt/llvm-libs/libgmpxx.bc /usr/local/lib/libgmpxx.a
 
ENV CPPFLAGS="-I/usr/local/include"
ENV LDFLAGS="-L/usr/local/lib"

WORKDIR /build/gnucobol-3.2
RUN ./configure --prefix=/usr/local --disable-shared --enable-strict-accept --without-db \
          --with-xml2=no --with-curses=no \
     && make  -C libcob -j"$(nproc)" \
     && make  -C libcob install \
     && install -Dm644 libcob.h /usr/local/include/libcob.h \
     && mkdir   -p /usr/local/include/libcob \
     && cp -a libcob/*.h /usr/local/include/libcob/

RUN set -eux; \
    LIB=$(find /usr/local -name libcob.a -print -quit); \
    extract-bc "$LIB"; \
    mkdir -p /opt/llvm-libs; \
    mv "${LIB%.a}.bca" /opt/llvm-libs/libcob.bca
 
WORKDIR /home/klee
COPY testgen.py .

ENTRYPOINT ["python3", "/home/klee/testgen.py"]
