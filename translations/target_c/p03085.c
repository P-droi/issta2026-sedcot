#include <stdio.h>

int main() {
  char in;
  in = getchar();
  if(in=='A') printf("T");
  if(in=='C') printf("G");
  if(in=='G') printf("C");
  if(in=='T') printf("A");
  return 0;
}