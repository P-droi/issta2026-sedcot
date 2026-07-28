#include<stdio.h>
#include<stdlib.h>
#include<math.h>

typedef long long int int64;

#define MAX(a,b) ((a)>(b)?(a):(b))
#define MIN(a,b) ((a)<(b)?(a):(b))
#define ABS(a) ((a)>(0)?(a):-(a))

void run(void){
  int n,k;
  scanf("%d%d",&n,&k);
  int *x=(int *)malloc(sizeof(int)*n);
  int i;
  for(i=0;i<n;i++) scanf("%d",x+i);
  int min=100000000*3;
  for(i=0;i+k-1<n;i++){
    int d=MIN(ABS(x[i])+ABS(x[i+k-1]-x[i]),ABS(x[i+k-1])+ABS(x[i+k-1]-x[i]));
    min=MIN(min,d);
  }
  printf("%d\n",min);
}

int main(void){
  run();
  return 0;
}
